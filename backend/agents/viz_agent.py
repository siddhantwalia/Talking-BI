import os
from typing import Dict, Any, List
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

class VisualizationAgent:
    def __init__(self, model_name: str = "llama-3.3-70b-versatile"):
        self.api_key = os.getenv("GROQ_API_KEY")
        self.llm = ChatGroq(model_name=model_name, groq_api_key=self.api_key) if self.api_key else None
        
    async def generate_viz_config(self, user_query: str, query_result: List[Dict[str, Any]]) -> Dict[str, Any]:
        prompt = ChatPromptTemplate.from_template("""
        You are a Data Visualization Expert. Generate a Plotly chart configuration based on the data provided.
        
        USER INTENT: {user_query}
        DATA (JSON): {query_result}
        
        Output **only** a JSON object with:
        - "chart_type": one of "bar", "line", "pie", "scatter"
        - "plotly_config": {{
            "data": [...],
            "layout": {{
              "template": "plotly_dark",
              "title": "...",
              "barmode": "group",
              "xaxis": {{ "title": "..." }},
              "yaxis": {{ "title": "..." }}
            }}
          }}

        RULES:
        1. Only use columns present in the DATA. Do not invent or guess "units" or other metrics if they aren't there.
        2. For "bar" charts, always use `barmode: "group"`.
        3. Use professional colors (e.g. #6366f1, #818cf8, #c084fc).
        4. Ensure the layout is responsive and clean.
        
        Only respond with the JSON object.
        """)
        
        if not self.llm:
            return {"error": "GROQ_API_KEY missing."}
            
        chain = prompt | self.llm | JsonOutputParser()
        
        try:
            result = await chain.ainvoke({"user_query": user_query, "query_result": query_result})
            return result
        except Exception as e:
            return {"error": f"Failed to generate visualization: {str(e)}"}
