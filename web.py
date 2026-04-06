from flask import Flask, request, jsonify, render_template_string
import os
from agent import create_chart

app = Flask(__name__)

HTML = '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>智能图表生成器</title>
    <style>
        body { font-family: -apple-system, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }
        h1 { color: #333; }
        textarea, input { width: 100%; padding: 10px; margin: 10px 0; font-size: 14px; }
        button { background: #007bff; color: white; padding: 10px 20px; border: none; cursor: pointer; }
        button:hover { background: #0056b3; }
        #result { margin-top: 20px; }
        img { max-width: 100%; border: 1px solid #ddd; }
        pre { background: #f5f5f5; padding: 10px; overflow-x: auto; }
        .loading { color: #666; }
    </style>
</head>
<body>
    <h1>智能图表生成器</h1>
    <p>输入自然语言需求，自动生成 Matplotlib 图表</p>
    
    <textarea id="request" rows="3" placeholder="例如：生成2024年各季度销售额柱状图">生成2024年各季度销售额柱状图</textarea>
    
    <button onclick="generate()">生成图表</button>
    
    <div id="result"></div>
    
    <script>
        async function generate() {
            const request = document.getElementById("request").value;
            const resultDiv = document.getElementById("result");
            resultDiv.innerHTML = "<p class=\"loading\">生成中...</p>";
            
            const response = await fetch("/api/generate", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({request: request})
            });
            
            const data = await response.json();
            
            if (data.success) {
                resultDiv.innerHTML = `
                    <h3>生成成功！</h3>
                    <p>图表类型: ${data.chart_type}</p>
                    <img src="/image?path=${encodeURIComponent(data.image_path)}" alt="图表">
                    <h4>生成代码:</h4>
                    <pre>${data.code.replace(/</g, "&lt;")}</pre>
                `;
            } else {
                resultDiv.innerHTML = `<p style="color: red;">失败: ${data.error}</p>`;
            }
        }
    </script>
</body>
</html>
'''

@app.route("/")
def index():
    return HTML

@app.route("/api/generate", methods=["POST"])
def generate():
    data = request.json
    request_text = data.get("request", "")
    
    result = create_chart(request_text)
    
    return jsonify({
        "success": result["success"],
        "image_path": result.get("image_path"),
        "chart_type": result.get("chart_type"),
        "code": result.get("code"),
        "error": result.get("error")
    })

@app.route("/image")
def get_image():
    path = request.args.get("path", "")
    if path and os.path.exists(path):
        with open(path, "rb") as f:
            from flask import send_file
            import io
            return send_file(io.BytesIO(f.read()), mimetype="image/png")
    return "Not found", 404

if __name__ == "__main__":
    print("=" * 50)
    print("智能图表生成器 (Flask)")
    print("http://127.0.0.1:5000")
    print("=" * 50)
    app.run(host="127.0.0.1", port=5000, debug=False)
