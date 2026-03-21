import os
import re
from datetime import datetime

import cv2
import numpy as np
import pandas as pd
import pytesseract

# -----------------------------------------------------------------------------
# Tesseract 실행 파일 경로 지정
# - 요청 사항에 따라 Windows 기본 설치 경로를 명시합니다.
# - Windows 환경에서 그대로 사용할 수 있도록 하드코딩합니다.
# - 다른 위치에 설치했다면 아래 경로만 바꾸면 됩니다.
# -----------------------------------------------------------------------------
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# LOT 번호 형식 예시: 260321-IH1-01
LOT_PATTERN = re.compile(r"\d{6}-[A-Za-z]+\d*-\d+")
# 데이터 행 형식 예시: "1 70.8", "2 72.0"
VALUE_PATTERN = re.compile(r"(\d+)\s+(\d+(?:\.\d+)?)")

# 입력/출력 경로 설정
SCANS_DIR = "scans"
OUTPUT_PREFIX = "경도데이터_추출결과"


def ensure_scans_directory() -> None:
    """입력용 scans 폴더가 없으면 생성하고 사용자에게 안내합니다."""
    if not os.path.isdir(SCANS_DIR):
        os.makedirs(SCANS_DIR, exist_ok=True)
        raise FileNotFoundError(
            f"'{SCANS_DIR}' 폴더가 없어서 새로 만들었습니다. "
            "처리할 이미지 파일을 넣은 뒤 다시 실행해 주세요."
        )


def list_image_files(folder_path: str) -> list[str]:
    """scans 폴더 안의 이미지 파일만 골라 파일명 기준으로 정렬해서 반환합니다."""
    allowed_ext = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
    files = []

    for name in os.listdir(folder_path):
        full_path = os.path.join(folder_path, name)
        ext = os.path.splitext(name)[1].lower()
        if os.path.isfile(full_path) and ext in allowed_ext:
            files.append(full_path)

    return sorted(files)


def preprocess_for_ocr(image: np.ndarray, enlarge: bool = True) -> np.ndarray:
    """
    OCR 인식률 향상을 위한 전처리 함수.

    처리 순서:
    1) 그레이스케일 변환
    2) 필요 시 확대
    3) 노이즈 완화를 위한 가우시안 블러
    4) Otsu 이진화

    주의:
    - 모든 스캔 이미지 품질이 같지 않기 때문에 완벽한 만능 전처리는 아닙니다.
    - 하지만 일반적인 흑백/회색 스캔 문서에서 OCR 성능을 끌어올리는 데 도움이 됩니다.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    if enlarge:
        gray = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)

    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return thresh


def extract_lot_number(image: np.ndarray, image_name: str) -> str:
    """
    이미지 상단 20% 영역에서 LOT 번호를 OCR로 추출합니다.

    실패 시 반드시 input()으로 사용자가 직접 입력할 수 있도록 Fallback 처리합니다.
    """
    height = image.shape[0]
    top_region = image[: int(height * 0.2), :]
    processed = preprocess_for_ocr(top_region, enlarge=True)

    # LOT 번호는 대개 짧은 문자열이므로 PSM 6(한 덩어리 텍스트)로 시도합니다.
    text = pytesseract.image_to_string(processed, config="--psm 6")
    match = LOT_PATTERN.search(text)

    if match:
        return match.group(0)

    print("\n[LOT OCR 실패]")
    print(f"파일명: {image_name}")
    print("OCR로 LOT 번호를 찾지 못했습니다.")
    user_input = input("LOT 번호를 직접 입력해 주세요 (예: 260321-IH1-01): ").strip()

    while not LOT_PATTERN.fullmatch(user_input):
        print("입력 형식이 올바르지 않습니다. 예시 형식: 260321-IH1-01")
        user_input = input("LOT 번호를 다시 입력해 주세요: ").strip()

    return user_input


def split_left_right(image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """원본 이미지를 세로 중앙 기준으로 좌/우 두 개의 이미지로 분할합니다."""
    height, width = image.shape[:2]
    mid_x = width // 2
    left_image = image[:, :mid_x]
    right_image = image[:, mid_x:]
    return left_image, right_image


def extract_values_from_text(text: str) -> list[str]:
    """
    OCR 텍스트에서 순번은 버리고 실제 데이터값만 추출합니다.

    정규표현식: (순번) (실제값)
    - 예: "1 70.8" -> "70.8"
    - 예: "2 72.0" -> "72.0"

    '* CLEAR *' 같은 문구는 패턴에 맞지 않으므로 자동으로 무시됩니다.
    """
    values = []
    for _index_no, actual_value in VALUE_PATTERN.findall(text):
        values.append(actual_value)
    return values


def extract_data_values(image: np.ndarray) -> list[str]:
    """
    데이터 영역을 읽어 실제 경도 데이터값만 순차 리스트로 반환합니다.

    핵심 요구사항 반영:
    1) 이미지 전체를 좌/우로 나눕니다.
    2) Left Image를 먼저 OCR 합니다.
    3) Right Image를 다음에 OCR 합니다.
    4) 각 OCR 결과에서 실제 데이터값만 뽑아 하나의 리스트에 이어 붙입니다.

    추가 보정:
    - LOT 번호 같은 상단 손글씨가 데이터 인식에 방해될 수 있어,
      데이터 OCR 단계에서는 상단 20%를 제외한 하단 80% 중심으로 읽습니다.
    """
    height = image.shape[0]
    bottom_region = image[int(height * 0.2):, :]
    left_image, right_image = split_left_right(bottom_region)

    left_processed = preprocess_for_ocr(left_image, enlarge=True)
    right_processed = preprocess_for_ocr(right_image, enlarge=True)

    # 줄 단위 숫자 인식이 중요하므로 PSM 6 사용
    left_text = pytesseract.image_to_string(left_processed, config="--psm 6")
    right_text = pytesseract.image_to_string(right_processed, config="--psm 6")

    left_values = extract_values_from_text(left_text)
    right_values = extract_values_from_text(right_text)

    return left_values + right_values


def chunk_list(values: list[str], chunk_size: int = 8) -> list[list[str]]:
    """리스트를 앞에서부터 chunk_size개씩 잘라 2차원 리스트로 만듭니다."""
    return [values[i:i + chunk_size] for i in range(0, len(values), chunk_size)]


def build_output_rows(lot_number: str, values: list[str]) -> list[list[str]]:
    """
    엑셀 행 단위 구조로 변환합니다.

    출력 형식:
    1열: LOT 번호
    2~9열: 데이터 8개

    마지막 그룹이 8개보다 적으면 엑셀 열 수를 맞추기 위해 빈 문자열로 채웁니다.
    """
    rows = []
    for group in chunk_list(values, chunk_size=8):
        padded_group = group + [""] * (8 - len(group))
        rows.append([lot_number] + padded_group)
    return rows


def choose_output_path() -> str:
    """
    결과 파일 저장 위치를 정합니다.

    우선순위:
    1) Windows 바탕화면 경로가 실제로 존재하면 바탕화면 저장
    2) 아니면 현재 실행 폴더 저장
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{OUTPUT_PREFIX}_{timestamp}.xlsx"

    desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
    if os.path.isdir(desktop_path):
        return os.path.join(desktop_path, filename)

    return os.path.join(os.getcwd(), filename)


def main() -> None:
    """프로그램 전체 실행 흐름을 담당합니다."""
    try:
        ensure_scans_directory()
    except FileNotFoundError as exc:
        print(exc)
        return

    image_files = list_image_files(SCANS_DIR)
    if not image_files:
        print(f"'{SCANS_DIR}' 폴더 안에 처리할 이미지가 없습니다.")
        return

    all_rows = []

    for image_path in image_files:
        print(f"처리 중: {image_path}")
        image = cv2.imread(image_path)

        if image is None:
            print(f"이미지를 열 수 없어 건너뜁니다: {image_path}")
            continue

        lot_number = extract_lot_number(image, os.path.basename(image_path))
        values = extract_data_values(image)

        if not values:
            print(f"데이터값을 찾지 못했습니다: {image_path}")
            continue

        rows = build_output_rows(lot_number, values)
        all_rows.extend(rows)

        print(f"  - LOT 번호: {lot_number}")
        print(f"  - 추출 데이터 수: {len(values)}개")
        print(f"  - 생성 행 수: {len(rows)}행")

    if not all_rows:
        print("최종 저장할 데이터가 없습니다.")
        return

    columns = ["LOT", "값1", "값2", "값3", "값4", "값5", "값6", "값7", "값8"]
    df = pd.DataFrame(all_rows, columns=columns)

    output_path = choose_output_path()
    df.to_excel(output_path, index=False)

    print("\n작업이 완료되었습니다.")
    print(f"엑셀 저장 경로: {output_path}")


if __name__ == "__main__":
    main()
