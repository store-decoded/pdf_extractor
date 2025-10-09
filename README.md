# PDF Extractor

This project is a Python FastAPI application that processes PDF files. It utilizes fonttools to repair fonts and PDFMiner to extract text blocks, returning the cleaned data in a structured format. This API is designed for developers who need a quick solution to fix fonts in PDFs and extract text content for further analysis or manipulation. 
Features 

    Upload a PDF file for processing.
    Automatically check and repair fonts in the PDF using fonttools.
    Extract text from the PDF into TJ blocks using PDFMiner.
    Return the extracted text blocks as a list of dictionaries containing the normalized text content.
     


##TODO
make sure you have a loadable model available on the path shown below:
model_arch = os.getenv("MODEL_ARCH","vit") 
model_version = os.getenv("MODEL_VERSION","v2") 
renewal = os.getenv("FORCE_RENEW","false")
model_dir = f"./resources/glyph_classifier_{model_arch}/{model_version}"
with default values of env it would be:
```bash
./resources/glyph_classifier_vit/v2/{all_model_related_files}
```
if your model is VIT make sure config.json exist in:

```bash
./resources/glyph_classifier_vit/v2/config.json" path to load
```
in case you model is YOLO there is no need to define anything but the path containing your weights of best.pt and last.pt files
```bash
./resources/glyph_classifier_yolo/v2/{your_pth_files}.pt" path to load
```
## Requirements 

- colorlog>=6.9.0
- fastapi==0.111.0
- fonttools==4.53.0
- minio>=7.2.18
- numpy==2.0.0
- openpyxl==3.1.4
- pandas==2.2.2
- pdfminer-six[image]==20231228
- pillow==10.3.0
- pymupdf==1.24.5
- requests==2.32.3
- scipy==1.13.1
- svgpathtools==1.6.1
- svgwrite==1.4.3
- torch>=2.8.0
- transformers>=4.56.2
- wand==0.6.13


Installation 

    Clone the repository: 
    bash

git clone git@github.com:store-decoded/pdf_extractor.git
cd pdf_extractor
 
 

Create a virtual environment: 
bash```
uv venv
source .venv/bin/activate  # On Windows use `venv\Scripts\activate`
 ```
 

Install the required packages: 
```bash
uv sync
uv pip install -e .
```  
     
     

Usage 

    Start the FastAPI server: 
```bash
extractor run -H 0.0.0.0 -p 8585 -v v1 --config ./resources/config.yaml
```    

    

Open your browser and go to http://127.0.0.1:8585/docs  to access the Swagger UI or use an API client like Postman to interact with the API. 
     

API Endpoint 

POST /extract/

Description : Upload a PDF file and receive a list of dictionaries containing the extracted and normalized text. 

Request : 
    file: The PDF file to be processed.
        

Response : 
    200 OK: A list of dictionaries, where each dictionary contains the normalized text from a TJ block.
    400 Bad Request: If the input file is not a valid PDF.
        
    

Example Request 

Using curl: 
bash
 
 
 
```bash
curl -X POST "http://127.0.0.1:8585/extract" -F "file=@path_to_your_pdf_file.pdf"
```
 
Example Response 
json
 
 
 

Each dictionary contains: 

    block_number: The index of the text block.
    text: The normalized text content of that block.
     

Notes 

    Ensure that the PDF file has the appropriate rights to be processed.
    The font repair process may not always recover the font perfectly, depending on the source PDF.
    Normalization of text may include lowercase conversion, stripping whitespace, etc. Customize as needed.
     

Contributing 

Contributions are welcome! Feel free to open issues or submit pull requests. 
License 

This project is licensed under the MIT License. See the LICENSE  file for details. 
Contact 

For questions or inquiries, please contact [hashempourian.a@gmail.com]. 
