import io
import pathlib
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from extractor.operators.repair import repair_pdf
from extractor.operators.extract import Extract
from extractor.utils.conf_loader import ConnectionInfo
import fitz
from contextlib import asynccontextmanager

from extractor.utils.conf_loader import ConnectionInfo
from extractor.client.minio import  get_model
from extractor.operators.model import VitGlyphClassifier

from PIL import Image
import glob
import time
import numpy as np


MODEL_DIR= None
MODEL_CFG= None
CNN= None
RESOLVER= None
EXTRACTOR= None
@asynccontextmanager
async def lifespan(app: FastAPI):
    global MODEL_DIR,MODEL_CFG,CNN,RESOLVER,EXTRACTOR
    CNN = ConnectionInfo('resources/config.yml')
    MODEL_DIR,MODEL_CFG = get_model(CNN.Storage)
    mapping_dir = './resources/glyph_unicode_mappings.csv'
    RESOLVER = VitGlyphClassifier(MODEL_DIR,MODEL_CFG,mapping_dir)
    EXTRACTOR= Extract(RESOLVER)
    yield
app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/extract/")
async def extract(file: UploadFile = File(...)):
    global MODEL_DIR,MODEL_CFG,CNN,RESOLVER,EXTRACTOR
    try:
        contents = await file.read()
        document = fitz.open(stream=contents)
        repaired_pdf = repair_pdf(document=document,resolver=RESOLVER)
        if repaired_pdf is None:
            raise HTTPException(status_code=400, detail="Failed to repair PDF file.")
        pdf_buffer = io.BytesIO()
        repaired_pdf.save(pdf_buffer)
        pdf_buffer.seek(0)
        tj_blocks = EXTRACTOR.get_tj_blocks(pdf_buffer)
        return EXTRACTOR.extract_rtl_text_blocks(tj_blocks)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred while uploading the file: {str(e)}",
        )

