import os
from typing import Dict, Any, List
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

class InsightAgent:
    def __init__(self, model_name: str = "llama-3.3-70b-versatile"):
        self.api_key = os.getenv("GROQ_API_KEY")
        self.llm = ChatGroq(model_name=model_name, groq_api_key=self.api_key) if self.api_key else None
        
    async def generate_insight(self, user_query: str, query_result: List[Dict[str, Any]]) -> str:
        prompt = ChatPromptTemplate.from_template("""
        You are a BI Analyst. Analyze the data and provide insights for: {user_query}
        DATA: {query_result}
        
        Provide:
        1. Summary.
        2. Key findings.
        3. Business impact.
        """)
        
        if not self.llm:
            return "GROQ_API_KEY missing."
            
        chain = prompt | self.llm | StrOutputParser()
        return await chain.ainvoke({"user_query": user_query, "query_result": query_result})
