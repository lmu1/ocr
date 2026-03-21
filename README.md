 (cd "$(git rev-parse --show-toplevel)" && git apply --3way <<'EOF' 
diff --git a/README.md b/README.md
new file mode 100644
index 0000000000000000000000000000000000000000..c69b6f452aa9283de185ce5b08d3246425df5491
--- /dev/null
+++ b/README.md
@@ -0,0 +1,26 @@
+# OCR 경도 데이터 추출기
+
+`ocr_extract.py`는 `scans` 폴더 안의 스캔 이미지에서 다음 정보를 읽어 엑셀로 저장합니다.
+
+- 상단 20% 영역의 LOT 번호
+- 하단 영역 좌/우 컬럼의 경도 데이터
+- 데이터는 8개씩 한 줄로 정리
+
+## 사용 방법
+
+1. Windows에 Tesseract OCR을 기본 경로로 설치합니다.
+   - `C:\Program Files\Tesseract-OCR\tesseract.exe`
+2. 필요한 라이브러리를 설치합니다.
+   - `pip install opencv-python pytesseract pandas numpy openpyxl`
+3. 프로젝트 폴더 안에 `scans` 폴더를 만들고 스캔 이미지를 넣습니다.
+4. 아래 명령으로 실행합니다.
+   - `python ocr_extract.py`
+5. 결과 파일은 바탕화면이 있으면 바탕화면에, 아니면 현재 폴더에 저장됩니다.
+
+## 처리 규칙
+
+- LOT 번호는 정규식 `\d{6}-[A-Za-z]+\d*-\d+` 로 추출합니다.
+- 데이터는 좌측 컬럼을 먼저 읽고 우측 컬럼을 나중에 읽습니다.
+- 각 데이터 행에서 순번은 버리고 실제 숫자값만 저장합니다.
+- `* CLEAR *` 같은 불필요한 텍스트는 정규식 매칭에서 제외되어 무시됩니다.
+- LOT 번호 OCR이 실패하면 사용자가 직접 입력할 수 있습니다.
 
EOF
)
