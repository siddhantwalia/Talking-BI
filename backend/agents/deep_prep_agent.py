import os
from typing import List, Dict, Any
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

class DeepPrepAgent:
    def __init__(self, model_name: str = "llama-3.3-70b-versatile"):
        self.api_key = os.getenv("GROQ_API_KEY")
        self.llm = ChatGroq(model_name=model_name, groq_api_key=self.api_key) if self.api_key else None
        
    async def refine_data(self, user_query: str, raw_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        prompt = ChatPromptTemplate.from_template("""
        You are a Data Cleaning Specialist. Your goal is to prepare and normalize raw records for BI visualization.
        
        USER KPI/QUERY: {user_query}
        RAW DATA: {raw_data}
        
        INSTRUCTIONS:
        1. Clean the 'raw_data' by:
           - Removing duplicates.
           - Trimming whitespace from strings.
           - Handling nulls (replace with 0 for metrics, "N/A" for dimensions).
           - Ensuring consistent date formats if applicable.
        2. Identify 'quality_issues' found.
        3. List 'transformations' applied.
        
        Output ONLY a JSON object:
        {{
          "cleaned_rows": [...],
          "quality_issues": ["..."],
          "transformations": ["..."],
          "row_count": 0
        }}
        """)
        
        if not self.llm:
            return {"error": "GROQ_API_KEY missing."}

        chain = prompt | self.llm | JsonOutputParser()
        
        try:
            result = await chain.ainvoke({
                "user_query": user_query,
                "raw_data": raw_data[:50] # Limit context window for prep if data is large
            })
            return result
        except Exception as e:
            return {"error": f"Failed to refine data: {str(e)}"}
