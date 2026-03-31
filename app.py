import os
import json
import tempfile
import traceback
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

app = Flask(__name__, static_folder='static')
CORS(app)


def extract_pdf_content(pdf_path):
    """Extract text, tables, and page images from PDF."""
    results = []
    
    # Try pdfplumber first for text + tables
    try:
        import pdfplumber
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages):
                page_data = {"page": i + 1, "text": "", "tables": [], "ocr_text": ""}
                
                # Extract text
                text = page.extract_text()
                if text:
                    page_data["text"] = text
                
                # Extract tables
                tables = page.extract_tables()
                for j, table in enumerate(tables):
                    if table:
                        formatted_table = f"\n[TABLE {j+1} on Page {i+1}]\n"
                        for row in table:
                            clean_row = [str(cell).strip() if cell else "" for cell in row]
                            formatted_table += " | ".join(clean_row) + "\n"
                        page_data["tables"].append(formatted_table)
                
                results.append(page_data)
    except Exception as e:
        print(f"pdfplumber error: {e}")
    
    # OCR fallback for pages with no text (scanned/image pages)
    try:
        import pytesseract
        from pdf2image import convert_from_path
        
        images = convert_from_path(pdf_path, dpi=200)
        for i, img in enumerate(images):
            if i < len(results):
                # If page has little/no text, do OCR
                if len(results[i]["text"].strip()) < 50:
                    ocr_text = pytesseract.image_to_string(img)
                    results[i]["ocr_text"] = ocr_text
            else:
                ocr_text = pytesseract.image_to_string(img)
                results.append({"page": i + 1, "text": "", "tables": [], "ocr_text": ocr_text})
    except Exception as e:
        print(f"OCR error: {e}")
    
    return results


def format_extracted_content(page_results):
    """Format page results into a single string."""
    output = []
    for page_data in page_results:
        output.append(f"\n{'='*60}")
        output.append(f"PAGE {page_data['page']}")
        output.append('='*60)
        
        if page_data.get("text"):
            output.append("\n[TEXT CONTENT]")
            output.append(page_data["text"])
        
        for table in page_data.get("tables", []):
            output.append(table)
        
        if page_data.get("ocr_text"):
            output.append("\n[OCR EXTRACTED TEXT]")
            output.append(page_data["ocr_text"])
        
        if not page_data.get("text") and not page_data.get("ocr_text") and not page_data.get("tables"):
            output.append("[ILLEGIBLE OR EMPTY PAGE]")
    
    return "\n".join(output)


@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


@app.route('/api/extract-pdf', methods=['POST'])
def extract_pdf():
    """Extract raw text content from PDF — no AI, just extraction."""
    try:
        if 'pdf' not in request.files:
            return jsonify({"error": "No PDF file provided"}), 400
        
        pdf_file = request.files['pdf']
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as tmp:
            pdf_file.save(tmp.name)
            tmp_path = tmp.name
        
        try:
            page_results = extract_pdf_content(tmp_path)
            raw_content = format_extracted_content(page_results)
        finally:
            os.unlink(tmp_path)
        
        if not raw_content.strip():
            return jsonify({"error": "Could not extract any content from PDF"}), 400
        
        return jsonify({
            "success": True,
            "content": raw_content,
            "pages": len(page_results)
        })
    
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


if __name__ == '__main__':
    os.makedirs('static', exist_ok=True)
    print("SDD Study Server starting on http://localhost:5000")
    app.run(debug=True, port=5000)
