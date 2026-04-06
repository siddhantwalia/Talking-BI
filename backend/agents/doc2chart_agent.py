import os
from typing import List, Dict, Any, Optional
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

# Keywords that map user language to Plotly chart types
CHART_TYPE_KEYWORDS: Dict[str, str] = {
    "scatter": "scatter",
    "scatter plot": "scatter",
    "bubble": "scatter",
    "bar chart": "bar",
    "column chart": "bar",
    "horizontal bar": "horizontal-bar",
    "line chart": "line",
    "area chart": "area",
    "pie chart": "pie",
    "donut": "donut",
    "pie graph": "pie",
    "heatmap": "heatmap",
    "heat map": "heatmap",
    "treemap": "treemap",
    "tree map": "treemap",
}

def detect_requested_chart_type(query: str) -> Optional[str]:
    """Detect if the user explicitly requested a specific chart type."""
    query_lower = query.lower()
    for phrase in sorted(CHART_TYPE_KEYWORDS.keys(), key=len, reverse=True):
        if phrase in query_lower:
            return CHART_TYPE_KEYWORDS[phrase]
    return None


class Doc2ChartAgent:
    def __init__(self, model_name: str = "llama-3.3-70b-versatile"):
        self.api_key = os.getenv("GROQ_API_KEY")
        self.llm = ChatGroq(model_name=model_name, groq_api_key=self.api_key) if self.api_key else None

    async def generate_dashboard_spec(
        self,
        user_query: str,
        cleaned_data: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        available_columns = list(cleaned_data[0].keys()) if cleaned_data else []
        row_count = len(cleaned_data)

        forced_chart_type = detect_requested_chart_type(user_query)
        chart_type_instruction = (
            f"IMPORTANT: The user explicitly requested a '{forced_chart_type}' chart. "
            f"Use recommended_type: \"{forced_chart_type}\"."
            if forced_chart_type
            else "Choose the most appropriate chart type from: bar, line, scatter, pie, area, heatmap, treemap, horizontal-bar."
        )

        prompt = ChatPromptTemplate.from_template("""
        You are a Strategic BI Analyst. Recommend 1 to 4 effective charts.

        USER QUERY: {user_query}
        AVAILABLE COLUMNS: {available_columns}
        DATA SAMPLE: {data_sample}

        CHART TYPE RULE: {chart_type_instruction}

        SPECIFIC CHART RULES:
        1. HEATMAP: Requires TWO categorical dimensions and ONE numeric value.
           - x_field: 1st category (e.g., Region)
           - y_categorical_field: 2nd category (e.g., Category)
           - y_fields: [numeric_value] (Intensity)
        2. TREEMAP: Requires ONE category (x_field) and ONE value (y_fields).
        3. SCATTER: Requires TWO numeric columns (x_field and y_fields[0]).
        4. HORIZONTAL-BAR: Same as bar but use recommended_type: "horizontal-bar".
        
        Output ONLY valid JSON:
        {{
          "dashboard_strategy": "...",
          "chart_slots": [
            {{
              "slot": 1,
              "recommended_type": "heatmap",
              "x_field": "Region",
              "y_categorical_field": "Category",
              "y_fields": ["Sales"],
              "title": "...",
              "reason": "..."
            }}
          ],
          "narrative": {{ "headline": "...", "risk": "...", "opportunity": "...", "recommended_action": "..." }}
        }}
        """)

        if not self.llm:
            return {"chart_slots": [], "error": "GROQ_API_KEY missing."}

        chain = prompt | self.llm | JsonOutputParser()

        try:
            result = await chain.ainvoke({
                "user_query": user_query,
                "row_count": row_count,
                "available_columns": available_columns,
                "data_sample": cleaned_data[:10],
                "chart_type_instruction": chart_type_instruction,
            })
            
            # Post-process security: ensure columns actually exist
            if "chart_slots" in result:
                for slot in result["chart_slots"]:
                    if forced_chart_type:
                        slot["recommended_type"] = forced_chart_type
                    # Column validation
                    if slot.get("x_field") not in available_columns:
                        slot["x_field"] = available_columns[0] if available_columns else ""
                    if slot.get("y_categorical_field") and slot.get("y_categorical_field") not in available_columns:
                        del slot["y_categorical_field"]

            return result
        except Exception as e:
            return {"chart_slots": [], "error": str(e)}
