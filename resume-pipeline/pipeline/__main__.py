import os

import uvicorn
from dotenv import load_dotenv

load_dotenv()
uvicorn.run("pipeline.api:app", host="0.0.0.0", port=int(os.getenv("PORT", "3001")))
