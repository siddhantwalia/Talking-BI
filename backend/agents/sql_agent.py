import os
from typing import List, Dict, Any
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

import asyncio

class SQLAgent:
    def __init__(self, model_name: str = "llama-3.3-70b-versatile"):
        self.api_key = os.getenv("GROQ_API_KEY")
        self.llm = ChatGroq(model_name=model_name, groq_api_key=self.api_key) if self.api_key else None
        
    async def generate_query_plan(self, user_query: str, context: Dict[str, Any], memory: str = "") -> Dict[str, Any]:
        prompt = ChatPromptTemplate.from_template("""
        You are an expert Data Discovery Agent. Your task is to map a high-level KPI to a JSON Query Plan.
        
        CONVERSATION MEMORY (recent context for follow-up queries):
        {memory}
        
        DATABASE CONTEXT:
        - Schema: {schema}
        - Sample Data (5 rows): {sample}
        
        USER KPI/REQUEST: {user_query}
        
        INSTRUCTIONS:
        1. Identify 'identified_metrics' as a list of numerical columns to aggregate.
        2. Identify 'identified_dimensions' as a list of categorical columns for grouping.
        3. Determine the 'aggregation' function (SUM, AVG, COUNT, MIN, MAX).
        4. Set 'group_by' columns.
        5. Set 'order_by' column.
        6. Identify 'filter_conditions' as a list: {{"column": "...", "operator": "...", "value": "..."}}.
        7. If CONVERSATION MEMORY is relevant to the query, use it to refine your plan.
        
        Strictly output ONLY a JSON object matching this structure:
        {{
          "identified_metrics": ["metric1", "metric2"],
          "identified_dimensions": ["dim1"],
          "aggregation": "SUM",
          "group_by": ["dim1"],
          "order_by": "metric1",
          "limit": 50,
          "filter_conditions": [],
          "query_description": "..."
        }}
        """)
        
        if not self.llm:
            return {"error": "GROQ_API_KEY missing."}

        chain = prompt | self.llm | JsonOutputParser()
        
        try:
            plan = await chain.ainvoke({
                "table_name": context.get("table_name", "data"),
                "schema": context.get("columns", []),
                "sample": context.get("sample", []),
                "user_query": user_query,
                "memory": memory or "No previous context.",
            })
            return plan
        except Exception as e:
            return {"error": f"Failed to generate query plan: {str(e)}"}
