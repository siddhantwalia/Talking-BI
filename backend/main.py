import sys
import os
import shutil
from typing import Optional, List, Dict, Any

# Add the project root to sys.path to allow absolute imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, HTTPException, UploadFile, File
from pydantic import BaseModel
from backend.utils.connectors import DuckDBConnector, SQLConnector, MongoConnector
from backend.agents.orchestrator import TalkingBIOrchestrator
from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware

# Load environment variables
load_dotenv()

app = FastAPI(title="Talking BI API", version="1.0.0")

# Add CORS middleware
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:5174").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize with default DuckDB/CSV Connector
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
if not os.path.exists(DATA_DIR):
    os.makedirs(DATA_DIR)

DEFAULT_FILE = os.path.join(DATA_DIR, "sales_data.csv")
active_connector = DuckDBConnector("sales", DEFAULT_FILE)
orchestrator = TalkingBIOrchestrator(active_connector)

class QueryRequest(BaseModel):
    query: str

class DBConnectRequest(BaseModel):
    type: str # 'sql' or 'mongo'
    connection_string: str
    table_name: Optional[str] = None
    database: Optional[str] = None
    collection: Optional[str] = None

@app.post("/query")
async def handle_query(request: QueryRequest):
    try:
        # Await the async orchestrator
        result = await orchestrator.process_query(request.query)
        
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
            
        return result
    except Exception as e:
        print(f"Error processing query: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/connect")
async def connect_db(request: DBConnectRequest):
    """Dynamic connection to a new SQL or Mongo source."""
    global active_connector, orchestrator
    try:
        if request.type == 'sql':
            active_connector = SQLConnector(request.connection_string, request.table_name)
        elif request.type == 'mongo':
            active_connector = MongoConnector(request.connection_string, request.database, request.collection)
        else:
            raise HTTPException(status_code=400, detail="Invalid connector type.")
        
        # Test connection by getting schema
        active_connector.get_schema()
        
        # Re-initialize orchestrator with new connector
        orchestrator = TalkingBIOrchestrator(active_connector)
        return {"message": f"Successfully connected to {request.type} source."}
    except Exception as e:
        print(f"Connection error: {e}")
        raise HTTPException(status_code=500, detail=f"Connection failed: {str(e)}")

@app.post("/clear_history")
async def clear_history():
    """Reset the orchestrator's conversation memory."""
    global orchestrator
    orchestrator.clear_history()
    return {"message": "Conversation memory cleared."}

@app.get("/datasets")
async def list_datasets():
    """List all available CSV files in the data directory."""
    try:
        if not os.path.exists(DATA_DIR):
            return {"datasets": []}
        
        files = [f for f in os.listdir(DATA_DIR) if f.endswith('.csv')]
        return {"datasets": files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/upload")
async def upload_dataset(file: UploadFile = File(...)):
    """Upload a new CSV file."""
    try:
        if not file.filename.endswith('.csv'):
            raise HTTPException(status_code=400, detail="Only CSV files are allowed.")
        
        file_path = os.path.join(DATA_DIR, file.filename)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        return {"message": f"Dataset {file.filename} uploaded."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8080, reload=True)
