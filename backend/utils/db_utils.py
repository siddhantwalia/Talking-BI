import pandas as pd
from typing import List, Dict, Any

class PlanExecutor:
    @staticmethod
    def execute(df: pd.DataFrame, plan: Dict[str, Any]) -> pd.DataFrame:
        """Executes a JSON Query Plan on a Pandas DataFrame."""
        if df.empty:
            return df
        
        result_df = df.copy()
        
        # 1. Filters
        for filter_cond in plan.get("filter_conditions", []):
            col = filter_cond.get("column")
            op = filter_cond.get("operator")
            val = filter_cond.get("value")
            
            if not col or col not in result_df.columns:
                continue
                
            try:
                if op == ">=":
                    result_df = result_df[result_df[col] >= val]
                elif op == "<=":
                    result_df = result_df[result_df[col] <= val]
                elif op == "==" or op == "=":
                    result_df = result_df[result_df[col] == val]
                elif op == ">":
                    result_df = result_df[result_df[col] > val]
                elif op == "<":
                    result_df = result_df[result_df[col] < val]
            except Exception:
                continue

        # 2. Aggregation
        agg_func_raw = str(plan.get("aggregation", "SUM")).upper()
        # Map 'AVG' to 'mean' for Pandas compatibility
        agg_func = "mean" if agg_func_raw == "AVG" else agg_func_raw.lower()
        
        metrics = plan.get("identified_metrics", [])
        if not isinstance(metrics, list):
            metrics = [metrics]
            
        if not metrics and plan.get("identified_metric"):
            metrics = [plan.get("identified_metric")]
            
        group_by = plan.get("group_by", [])
        if not isinstance(group_by, list):
            group_by = [group_by]
        
        if group_by and metrics:
            # Filter metrics that actually exist in the dataframe
            valid_metrics = [m for m in metrics if m in result_df.columns]
            valid_groups = [g for g in group_by if g in result_df.columns]
            
            if valid_metrics and valid_groups:
                try:
                    # Convert metrics to numeric to avoid 'avg' errors on object types
                    for m in valid_metrics:
                        result_df[m] = pd.to_numeric(result_df[m], errors='coerce')
                    
                    agg_map = {m: agg_func for m in valid_metrics}
                    result_df = result_df.groupby(valid_groups).agg(agg_map).reset_index()
                except Exception as e:
                    print(f"Aggregation failed: {e}")
                    # Fallback: just return the filtered data
                    pass

        # 3. Sort
        order_by = plan.get("order_by")
        if order_by and order_by in result_df.columns:
            result_df = result_df.sort_values(by=order_by, ascending=False)

        # 4. Limit
        limit = plan.get("limit", 50)
        result_df = result_df.head(limit)
        
        return result_df
