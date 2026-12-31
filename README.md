# AI 기반 실시간 수어 의료 지원 서비스

청각장애인이 통역사 없이 병원에서 접수하고 진료받을 수 있게 돕는 서비스다. 키오스크는 신분증을 카메라로 읽어 접수를 받는다. 진료실에서는 환자의 수어를 글로 바꾸고, 의사의 말은 수어 애니메이션으로 바꿔 보여 준다.

| ① 신분증 OCR | ② 본인 확인 |
|---|---|
| ![신분증을 카메라에 비추는 화면](docs/images/kiosk-1-ocr.jpg) | ![OCR로 읽은 이름, 생년월일, 성별을 확인하는 화면](docs/images/kiosk-2-check.jpg) |
| **③ 진료과 선택** | **④ 접수 완료** |
| ![진료과 8개를 고르는 화면](docs/images/kiosk-3-department.jpg) | ![대기번호와 진료실 약도 QR 화면](docs/images/kiosk-4-finish.jpg) |

키오스크 접수 화면. ①의 신분증과 ②의 이름, 생년월일은 가렸다.

- **기간:** 2025.04.04 ~ 2025.05.23 (7주)
- **인원:** 5명 (팀 if문밖은위험해)
- **과정:** 대구가톨릭대학교 경북 네트워크형 캠퍼스 SW아카데미 6기, 풀스택 개발자 양성과정
- **수상:**
  - 최우수상, 2025 풀스택개발자 양성과정 6기 프로젝트 발표회 (대구가톨릭대학교 SW전문인재양성사업단, 2025.05.29)
  - 최우수상, 경북 네트워크형 캠퍼스 SW아카데미 6기 최종 프로젝트 평가 (정보통신기획평가원장, 2025.06.04)

## 맡은 일 (zargo5276)

**OCR 본인 확인**
- 신분증 사진에서 이름, 생년월일, 성별을 뽑아 접수 정보를 채우는 기능
- 첫 판은 EasyOCR로 화면의 정한 영역을 읽는 방식 ([`idcard-ocr/`](idcard-ocr/))
- 최종판은 Google Cloud Vision API로 글자를 읽고, 그 위에 인식 예외 처리를 얹은 방식 ([`kiosk/ocr_engine.py`](kiosk/ocr_engine.py))
  - 주민등록번호 앞 7자리에서 생년월일과 성별 계산 (성별 자리 1~6)
  - 이름 후보에서 '주민등록증', '운전면허증' 같은 낱말 제외
  - 한 항목이라도 읽지 못하면 저장하지 않고 다시 찍게 함

**DB 설계와 접수 서버 (MySQL, Flask)**
- 환자, 접수, 진료과 세 표로 실제 병원의 접수 흐름을 담는 구조
- 키오스크 서버([`kiosk/app.py`](kiosk/app.py))는 환자 등록과 접수를, 관리자 서버([`manager/app.py`](manager/app.py))는 조회와 수정을 맡음
- 이름, 생년월일, 성별이 같은 환자가 다시 오면 새로 만들지 않고 기존 환자에 접수만 더함
- 진료과를 고르면 대기번호(지금까지 가장 큰 번호 + 1)와 접수 시각을 저장
- 관리자 페이지의 대기 목록, 진료과별 보기, 수정, 삭제, 진료 기록 조회, 입장 처리가 이 구조를 씀

```mermaid
erDiagram
    person_info ||--o{ patient : "접수"
    department ||--o{ patient : "진료과"
    person_info {
        int id PK
        string name "이름"
        date birth "생년월일"
        int age "나이"
        string gender "성별"
    }
    patient {
        int id PK
        int person_id FK
        int department_id FK
        int receipt_number "대기번호"
        bool is_waiting "대기 중"
        datetime registered_at "접수 시각"
    }
    department {
        int id PK
        string name "내과, 정형외과 등 8개"
    }
```

자료형은 코드에서 쓰는 값을 보고 적었다.

**그 밖에**
- 화면 기획 참여
- 수어 인식 개발 보조
- 최종 발표

## 서비스 흐름

![키오스크, 관리자, 의사, 환자 화면의 구성도](docs/images/screen-map.png)

1. **키오스크:** 신분증 OCR → 본인 확인(틀리면 다시 찍기) → 진료과 선택 → 대기번호와 진료실 약도 QR
2. **관리자 페이지:** 대기 환자 목록과 이름 검색, 환자 정보 수정과 삭제, 진료 기록 조회, 입장 처리
3. **진료실:** 환자가 수어로 증상을 말하면 의사 화면에 글로 나오고, 의사의 음성은 환자 화면에 수어 애니메이션으로 나옴

| 진료실, 환자 화면 | 진료실, 의사 화면 |
|---|---|
| ![수어를 글로 바꿔 보여 주는 화면](docs/images/room-patient.jpg) | ![의사의 말을 수어 아바타로 보여 주는 화면](docs/images/room-doctor.jpg) |

화면 설계는 대구농아인협회에서 수어 사용자를 인터뷰한 내용을 바탕으로 했다. 고령 사용자도 쓰기 쉽게 글자와 버튼을 크게 만들었다.

![관리자 페이지](docs/images/admin.jpg)

관리자 페이지. 환자 이름은 시연용 견본이다.

## 수어 인식 AI

이 저장소의 코드다.

1. MediaPipe Hands로 프레임마다 양손 관절 21개씩의 좌표를 뽑는다 (한 프레임 42×2 값).
2. 64프레임을 한 동작으로 묶어 정규화하고, 움직임이 거의 없는 구간을 거른 뒤 지수 이동 평균으로 떨림을 줄인다.
3. 프레임마다 CNN으로 손 모양을, LSTM으로 시간에 따른 변화를 읽어 단어를 고른다 (PyTorch).
4. 웹 서버판은 확신도 0.8 미만이면 결과를 내지 않고, 모인 단어는 Gemini API로 자연스러운 문장으로 잇는다.

- **데이터:** 의료 관련 단어 40개를 단어마다 영상 50개씩 직접 촬영. 회전, 크기, 밝기를 바꿔 늘림
- **결과:** 학습 정확도 98.3%, 검증 정확도 93.2% (팀 최종 발표 자료)
- **저장소의 모델:** 아래 23개 단어를 분류

| 분류 | 단어 |
|---|---|
| 신체 부위 | 가슴, 귀, 다리, 머리, 목, 무릎, 발, 발목, 복부, 손목뼈, 어깨, 팔, 팔꿈치, 허리 |
| 증상 | 구토, 기침, 아프다, 어지럽다, 열 |
| 대답과 인사 | 감사합니다, 맞다, 아니, 안녕하세요 |

웹 서버(`predict_with_gemini.py`, FastAPI)의 주소:

| 주소 | 하는 일 |
|---|---|
| `/` | 웹 화면 (`templates/index.html`) |
| `/video_feed` | 손 관절을 표시한 카메라 영상 |
| `/keywords` | 지금까지 알아본 단어 |
| `/gen_sentence?word=...` | 단어들로 만든 문장 |

## 기술 스택

| 부분 | 기술 |
|---|---|
| 수어 인식 | Python, MediaPipe, OpenCV, PyTorch, FastAPI, Uvicorn, Gemini API |
| OCR, DB | Google Cloud Vision API, EasyOCR, MySQL, Flask |
| 화면 | Flask(Jinja2), HTML, CSS, JavaScript, Web Speech API |
| 수어 애니메이션 | Unity(WebGL), DeepMotion |

## 실행 방법

```bash
pip install -r requirements.txt
```

**수어 인식**

학습 영상에는 사람이 찍혀 있어 저장소에 넣지 않았다. 학습된 23단어 모델(`best_model_cnn_lstm.pth`)이 들어 있어 4, 5번은 바로 해 볼 수 있다.

1. `python collect_video.py`: 단어마다 3초 영상 50개를 `dataset/<단어>/`에 촬영
2. `python extract_keypoints_to_file.py`: 손 관절 좌표를 `csv_output/aggregated_dataset.csv`로 모음
3. `python train.py`: 최대 150번 반복 학습(검증 성능이 오르지 않으면 일찍 멈춤). 검증 정확도가 가장 높은 모델을 `best_model_cnn_lstm.pth`로 저장
4. `python predict.py`: OpenCV 창에서 실시간 인식
5. 웹 서버: Gemini API 열쇠를 환경 변수 `GEMINI_API_KEY`에 넣고 `python predict_with_gemini.py` 실행 → http://127.0.0.1:8000

**키오스크 접수와 관리자 페이지**

화면 파일(HTML, CSS, 그림)은 팀 저장소 [hospitalkioskfrontend](https://github.com/kor-signtranslator/hospitalkioskfrontend)와 [manager](https://github.com/kor-signtranslator/manager)에 있다. 두 서버를 돌리려면 그 화면 파일을 각 폴더에 함께 두어야 한다.

1. MySQL에 `signdb` 데이터베이스와 위의 세 표를 만든다.
2. 환경 변수를 넣는다.
   - `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`: MySQL 접속 정보 (기본값 `localhost`, `root`, 빈 값, `signdb`)
   - `GOOGLE_APPLICATION_CREDENTIALS`: Google Cloud Vision API를 쓸 서비스 계정 열쇠 파일의 경로. 열쇠는 각자 Google Cloud에서 발급받는다.
3. 키오스크: `cd kiosk` 후 `python app.py`. 관리자 페이지: `cd manager` 후 `python app.py`. 둘 다 Flask 기본 주소 http://127.0.0.1:5000 을 쓰므로 동시에 돌리려면 하나의 포트를 바꾼다.

**OCR 첫 판 (EasyOCR)**

1. `python idcard-ocr/setROI.py`: 카메라 화면에서 신분증을 읽을 영역을 마우스로 정함
2. `python idcard-ocr/ocr.py`: 영역 안의 글자를 읽어 이름, 생년월일, 성별을 `info_result.txt`에 저장

`ocr.py`는 `roi_config.txt`에서 두 값(위, 아래)을 읽고, `setROI.py`는 네 값(x1, y1, x2, y2)을 쓴다. 두 파일을 함께 쓰려면 형식을 맞춰야 한다.

## 폴더 구성

| 파일, 폴더 | 내용 |
|---|---|
| `collect_video.py` | 웹캠으로 단어별 학습 영상 촬영 |
| `extract_keypoints_to_file.py` | 영상에서 손 관절 좌표를 뽑아 CSV로 모음 |
| `dataloader.py`, `train.py` | CSV를 읽어 CNN-LSTM 모델 학습 |
| `predict.py` | OpenCV 창에서 실시간 인식 |
| `predict_with_gemini.py`, `templates/` | 웹 서버판 (인식, 문장 만들기, 화면) |
| `best_model_cnn_lstm.pth`, `final_sign_model_cnn_lstm.pt` | 학습된 23단어 모델 (검증 정확도가 가장 높았던 것, 마지막 반복의 것) |
| `kiosk/` | 키오스크 서버(접수, 대기번호)와 OCR 최종판(Google Cloud Vision) |
| `manager/` | 관리자 페이지 서버(대기 목록, 수정, 삭제, 진료 기록, 입장 처리) |
| `idcard-ocr/` | 신분증 OCR 첫 판 (EasyOCR) |
| `prototype-3words/` | 세 단어(감사합니다, 아니, 안녕하세요)만 배운 초기 모델 |

## 팀

| GitHub | 맡은 일 |
|---|---|
| LeeSeYeung3327 (지금은 없는 계정) | 팀장. 수어 인식 AI 모델 개발, 기능 통합 |
| [ehdtjd701](https://github.com/ehdtjd701) | AI 인식 후처리(단어를 문장으로), 진료실 안내 QR |
| **[zargo5276](https://github.com/zargo5276)** (옛 계정 kmj5276) | OCR 본인 확인, DB 설계, 화면 기획 참여, 수어 인식 개발 보조, 발표 |
| [Min-Oh-01](https://github.com/Min-Oh-01) | Unity 수어 애니메이션 |
| HANDTOWER | UI 기획, 화면 구현 |

## 관련 저장소

서비스의 나머지 부분은 팀 조직 [kor-signtranslator](https://github.com/kor-signtranslator)에 있다.

| 저장소 | 내용 |
|---|---|
| [hospitalkioskfrontend](https://github.com/kor-signtranslator/hospitalkioskfrontend) | 키오스크 접수 화면 |
| [manager](https://github.com/kor-signtranslator/manager) | 관리자 페이지 화면 |
| [doctor](https://github.com/kor-signtranslator/doctor) | 진료실 화면과 수어 인식 최종판 |
| [Unity_SignLanguage](https://github.com/kor-signtranslator/Unity_SignLanguage) | Unity 수어 애니메이션 |

## 라이선스

라이선스를 붙이지 않았다. 팀의 공동 저작물이므로 코드를 보는 것 말고 복제, 수정, 배포하려면 저작자의 허락이 필요하다.
