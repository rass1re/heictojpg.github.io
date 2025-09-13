from flask import Flask, render_template, request, send_file, jsonify
import os
from PIL import Image
import pillow_heif
import zipfile
import io
import tempfile
import shutil
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB max file size

# تسجيل pillow_heif لدعم HEIC
pillow_heif.register_heif_opener()

# مجلد مؤقت لتخزين الملفات أثناء التحويل
UPLOAD_FOLDER = tempfile.gettempdir()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/convert', methods=['POST'])
def convert():
    try:
        files = request.files.getlist('files')
        if not files or len(files) == 0:
            return jsonify({"error": "No files uploaded"}), 400

        jpg_files = []
        
        # إنشاء مجلد مؤقت لكل عملية رفع
        temp_dir = tempfile.mkdtemp(dir=UPLOAD_FOLDER)
        print(f"Created temp directory: {temp_dir}")

        for f in files:
            if not f or not f.filename:
                continue
                
            filename = secure_filename(f.filename)
            if not filename.lower().endswith(('.heic', '.heif')):
                print(f"Skipping non-HEIC file: {filename}")
                continue
            
            print(f"Processing file: {filename}")
            
            # حفظ الملف مؤقتًا
            file_path = os.path.join(temp_dir, filename)
            f.save(file_path)
            print(f"File saved to: {file_path}")
            
            # التحقق من وجود الملف
            if not os.path.exists(file_path):
                print(f"File not found after saving: {file_path}")
                continue
            
            try:
                # تحويل HEIC إلى JPG
                print(f"Opening HEIC file: {file_path}")
                
                # استخدام PIL مباشرة بعد تسجيل pillow_heif
                with Image.open(file_path) as image:
                    # تحويل إلى RGB إذا لزم الأمر
                    if image.mode in ('RGBA', 'LA', 'P'):
                        image = image.convert('RGB')
                    
                    jpg_filename = os.path.splitext(filename)[0] + ".jpg"
                    jpg_path = os.path.join(temp_dir, jpg_filename)
                    
                    # حفظ كـ JPEG بجودة عالية
                    image.save(jpg_path, format="JPEG", quality=95, optimize=True)
                    jpg_files.append(jpg_path)
                    print(f"Successfully converted: {jpg_filename}")
                    
            except Exception as e:
                print(f"Error converting {filename}: {str(e)}")
                continue

        # التحقق من وجود ملفات محولة
        if not jpg_files:
            return jsonify({"error": "No valid HEIC files found or conversion failed"}), 400

        # إذا كان هناك ملف واحد فقط، أرسله مباشرة كصورة
        if len(jpg_files) == 1:
            jpg_path = jpg_files[0]
            download_name = os.path.basename(jpg_path)
            print(f"Sending single file: {download_name}")
            
            return send_file(
                jpg_path,
                mimetype='image/jpeg',
                as_attachment=True,
                download_name=download_name
            )

        # إذا كان هناك أكثر من ملف، قم بضغطها في ملف ZIP
        print(f"Creating ZIP with {len(jpg_files)} files")
        zip_buffer = io.BytesIO()
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for file_path in jpg_files:
                if os.path.exists(file_path):
                    arcname = os.path.basename(file_path)
                    zipf.write(file_path, arcname)
                    print(f"Added to ZIP: {arcname}")
        
        zip_buffer.seek(0)
        
        return send_file(
            zip_buffer,
            mimetype='application/zip',
            as_attachment=True,
            download_name='converted_images.zip'
        )

    except Exception as e:
        print(f"Conversion error: {str(e)}")
        return jsonify({"error": f"Conversion failed: {str(e)}"}), 500

    finally:
        # تنظيف المجلد المؤقت
        try:
            if 'temp_dir' in locals() and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
                print(f"Cleaned up temp directory: {temp_dir}")
        except Exception as cleanup_error:
            print(f"Cleanup error: {cleanup_error}")

@app.errorhandler(413)
def too_large(e):
    return jsonify({"error": "File too large"}), 413

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)