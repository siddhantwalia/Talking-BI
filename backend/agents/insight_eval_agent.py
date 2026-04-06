import os
from typing import List, Dict, Any
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

class InsightEvalAgent:
    def __init__(self, model_name: str = "llama-3.3-70b-versatile"):
        self.api_key = os.getenv("GROQ_API_KEY")
        self.llm = ChatGroq(model_name=model_name, groq_api_key=self.api_key) if self.api_key else None
        
    async def evaluate_insights(self, user_query: str, cleaned_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        prompt = ChatPromptTemplate.from_template("""
        You are a Business Intelligence Analyst. Generate deep business value from the data.
        
        USER KPI/QUERY: {user_query}
        CLEANED DATA (Sample): {data_sample}
        
        INSTRUCTIONS:
        1. Analyze the data to provide 6 types of insights:
           - Descriptive: What happened?
           - Diagnostic: Why did it happen?
           - Predictive: What is likely to happen?
           - Prescriptive: What should we do?
           - Evaluative: Is this good or bad?
           - Exploratory: What else should we look at?
        2. Identify the 'top_insight'.
        3. Generate 'voice_narration' optimized for Text-to-Speech (clear, engaging, informative).
        
        Strictly output ONLY a JSON object:
        {{
          "insights": {{
            "descriptive": "...",
            "diagnostic": "...",
            "predictive": "...",
            "prescriptive": "...",
            "evaluative": "...",
            "exploratory": "..."
          }},
          "top_insight": "...",
          "voice_narration": "..."
        }}
        """)
        
        if not self.llm:
            return {"error": "GROQ_API_KEY missing."}

        chain = prompt | self.llm | JsonOutputParser()
        
        try:
            result = await chain.ainvoke({
                "user_query": user_query,
                "data_sample": cleaned_data[:20]
            })
            return result
        except Exception as e:
            return {"error": f"Failed to generate insights: {str(e)}"}
