import asyncio
import os
from typing import Dict, Any, List, TypedDict, Optional
from backend.agents.sql_agent import SQLAgent
from backend.agents.deep_prep_agent import DeepPrepAgent
from backend.agents.doc2chart_agent import Doc2ChartAgent
from backend.agents.insight_eval_agent import InsightEvalAgent
from backend.utils.db_utils import PlanExecutor
from backend.utils.connectors import BaseConnector
from backend.agents.chat_agent import ChatAgent
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langgraph.graph import StateGraph, END

# --- State Definition ---
class AgentState(TypedDict):
    query: str
    intent: str
    schema: Any
    sample: Any
    plan: Optional[Dict[str, Any]]
    raw_data: Optional[List[Dict[str, Any]]]
    cleaned_data: Optional[List[Dict[str, Any]]]
    dashboard: Optional[Dict[str, Any]]
    insights: Optional[Dict[str, Any]]
    quality_issues: List[str]
    transformations: List[str]
    viz_required: bool
    chat_response: Optional[str]
    error: Optional[str]
    conversation_context: str  # Injected memory summary


class TalkingBIOrchestrator:
    def __init__(self, connector: BaseConnector):
        self.connector = connector
        self.sql_agent = SQLAgent()
        self.prep_agent = DeepPrepAgent()
        self.viz_agent = Doc2ChartAgent()
        self.insight_agent = InsightEvalAgent()
        self.chat_agent = ChatAgent()

        # Persistent conversation memory
        self.conversation_history: List[Dict[str, Any]] = []

        # Initialize LangGraph
        self.graph = self._build_graph()

    def _build_graph(self):
        workflow = StateGraph(AgentState)

        workflow.add_node("intent_classifier", self.intent_node)
        workflow.add_node("planner", self.planner_node)
        workflow.add_node("executor", self.executor_node)
        workflow.add_node("auditor", self.auditor_node)
        workflow.add_node("visualizer", self.visualizer_node)
        workflow.add_node("insight_generator", self.insight_node)
        workflow.add_node("chatter", self.chatter_node)

        workflow.set_entry_point("intent_classifier")

        workflow.add_conditional_edges(
            "intent_classifier",
            lambda x: "chatter" if x["intent"] == "GENERAL_CHAT" else "planner"
        )
        workflow.add_edge("planner", "executor")
        workflow.add_edge("executor", "auditor")
        workflow.add_conditional_edges(
            "auditor",
            lambda x: "visualizer" if x["viz_required"] else "insight_generator"
        )
        workflow.add_edge("visualizer", "insight_generator")
        workflow.add_edge("insight_generator", END)
        workflow.add_edge("chatter", END)

        return workflow.compile()

    def _build_memory_context(self) -> str:
        """Build a compact memory string from recent conversation history."""
        if not self.conversation_history:
            return "No previous conversation."
        lines = []
        for i, entry in enumerate(self.conversation_history[-4:], 1):
            summary = entry.get("insight_summary", "")[:200]
            cols = ", ".join(entry.get("columns_used", []))
            lines.append(f"[Turn {i}] Query: \"{entry['query']}\" | Key columns: {cols} | Summary: {summary}")
        return "\n".join(lines)

    def clear_history(self):
        """Reset conversation memory."""
        self.conversation_history = []

    # --- Nodes ---

    async def intent_node(self, state: AgentState):
        context = state.get("conversation_context", "")
        prompt = ChatPromptTemplate.from_template("""
        You are a query classifier for a Business Intelligence assistant.
        
        CONVERSATION HISTORY:
        {context}
        
        NEW QUERY: {query}
        
        Classify the query into one of these categories:
        - DATA_QUERY: Asks to analyze, visualize, or summarize data (e.g., "Show sales", "What is the average price?", "Show marketing charts").
        - FOLLOW_UP: References or continues a previous result (e.g., "now filter by East", "also show profit", "what about the other one?").
        - GENERAL_CHAT: Greetings, off-topic chat, or metadata questions like "Who are you?", "What is this data?", "Tell me about this dataset".
        
        NOTE: Metadata questions like "What is this data about?" or "Explain the columns" should be CURRENTLY classified as GENERAL_CHAT so they are handled by the context-aware chat agent.
        
        Respond with ONLY the category name: DATA_QUERY, FOLLOW_UP, or GENERAL_CHAT.
        """)
        chain = prompt | self.sql_agent.llm | StrOutputParser()
        intent = await chain.ainvoke({"query": state["query"], "context": context})
        return {"intent": intent.strip().upper()}

    async def planner_node(self, state: AgentState):
        schema = self.connector.get_schema()
        sample = self.connector.get_sample()
        context = {"columns": schema, "sample": sample}
        plan = await self.sql_agent.generate_query_plan(
            state["query"], context, memory=state.get("conversation_context", "")
        )
        return {"schema": schema, "sample": sample, "plan": plan}

    async def executor_node(self, state: AgentState):
        if "error" in state.get("plan", {}):
            return {"error": state["plan"]["error"]}
        try:
            raw_results = self.connector.execute_plan(state["plan"])
            raw_data = raw_results.to_dict(orient="records")
            prep_result = await self.prep_agent.refine_data(state["query"], raw_data)
            return {
                "raw_data": raw_data,
                "cleaned_data": prep_result["cleaned_rows"],
                "quality_issues": prep_result.get("quality_issues", []),
                "transformations": prep_result.get("transformations", [])
            }
        except Exception as e:
            return {"error": str(e)}

    async def auditor_node(self, state: AgentState):
        viz_required = True
        if not state.get("cleaned_data") or len(state["cleaned_data"]) < 2:
            viz_required = False
        return {"viz_required": viz_required}

    async def visualizer_node(self, state: AgentState):
        spec = await self.viz_agent.generate_dashboard_spec(state["query"], state["cleaned_data"])
        return {"dashboard": spec}

    async def insight_node(self, state: AgentState):
        insights = await self.insight_agent.evaluate_insights(state["query"], state["cleaned_data"])
        return {"insights": insights}

    async def chatter_node(self, state: AgentState):
        """Chat node with context-awareness of the active dataset."""
        schema = self.connector.get_schema()
        sample = self.connector.get_sample()
        resp = await self.chat_agent.chat(
            state["query"], 
            schema=schema, 
            sample=sample, 
            memory=state.get("conversation_context", "")
        )
        return {"chat_response": resp}

    async def process_query(self, user_query: str) -> Dict[str, Any]:
        memory_context = self._build_memory_context()

        initial_state: AgentState = {
            "query": user_query,
            "intent": "",
            "schema": None,
            "sample": None,
            "plan": None,
            "raw_data": None,
            "cleaned_data": None,
            "dashboard": {"chart_slots": []},
            "insights": None,
            "quality_issues": [],
            "transformations": [],
            "viz_required": False,
            "chat_response": None,
            "error": None,
            "conversation_context": memory_context,
        }

        final_state = await self.graph.ainvoke(initial_state)

        if final_state.get("error"):
            return {"error": final_state["error"]}

        if final_state["intent"] == "GENERAL_CHAT":
            return {
                "type": "chat",
                "query": user_query,
                "response": final_state["chat_response"]
            }

        # Store this exchange in memory
        insight_summary = ""
        if final_state.get("insights"):
            insight_summary = final_state["insights"].get("top_insight", "")
        columns_used = list(final_state["cleaned_data"][0].keys()) if final_state.get("cleaned_data") else []
        self.conversation_history.append({
            "query": user_query,
            "insight_summary": insight_summary,
            "columns_used": columns_used,
        })
        # Keep only last 10 exchanges
        self.conversation_history = self.conversation_history[-10:]

        return {
            "query": user_query,
            "query_plan": final_state["plan"],
            "data_quality": {
                "issues": final_state["quality_issues"],
                "transformations": final_state["transformations"],
                "row_count": len(final_state["cleaned_data"]) if final_state.get("cleaned_data") else 0
            },
            "dashboard": final_state["dashboard"],
            "insights": final_state["insights"],
            "raw_data": final_state["cleaned_data"][:50] if final_state.get("cleaned_data") else []
        }
