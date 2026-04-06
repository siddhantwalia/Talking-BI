import os
from typing import Dict, Any, List, Optional
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

class ChatAgent:
    def __init__(self, model_name: str = "llama-3.3-70b-versatile"):
        self.api_key = os.getenv("GROQ_API_KEY")
        self.llm = ChatGroq(model_name=model_name, groq_api_key=self.api_key) if self.api_key else None
        
    async def chat(self, user_query: str, schema: Optional[List[str]] = None, sample: Optional[List[Dict[str, Any]]] = None, memory: str = "") -> str:
        prompt = ChatPromptTemplate.from_template("""
        You are TalkBI's Context-Aware Assistant. Your goal is to guide the user, handle conversation, and explain their data.
        
        CONVERSATION HISTORY:
        {memory}
        
        CURRENT DATA CONTEXT (if available):
        - Schema: {schema}
        - Sample Record: {sample}
        
        USER QUERY: {user_query}
        
        INSTRUCTIONS:
        1. If the user asks "what is this data about?" or "what am I looking at?", use the SCHEMA and SAMPLE to explain. Mention specific key columns and give a concrete example of what a record contains (e.g., "This data tracks Sales and Profit across different Regions...").
        2. If the user asks how to provide data, tell them they can upload CSV files in the "Data Sources" view or just mention a filename.
        3. If there is NO data context and the user asks about data, explain that you don't have an active dataset yet and they should upload one.
        4. If the user is just saying 'hi', respond warmly and explain that you are an AI Data Analyst.
        5. Keep your response concise (max 4-5 sentences).
        
        Only respond with the text of the message.
        """)
        
        if not self.llm:
            return "Hello! I am TalkBI. (GROQ_API_KEY is missing, so I'm in basic mode)."

        chain = prompt | self.llm | StrOutputParser()
        
        try:
            return await chain.ainvoke({
                "user_query": user_query,
                "schema": schema or "No data loaded yet.",
                "sample": sample[0] if sample else "No records available.",
                "memory": memory or "No previous context."
            })
        except Exception as e:
            return f"Hi! I'm having a little trouble connecting right now, but I'm TalkBI, your data assistant. ({str(e)})"
