# BATTERY 시연 버전 — Streamlit Cloud 배포 안내

공개 링크로 BATTERY 시연 버전을 배포하는 순서입니다.
**GitHub와 Streamlit Cloud 계정 작업은 본인이 직접 해야 합니다.** 이 문서는 그 순서를 단계별로 정리한 것입니다.

준비물: 배포 패키지 폴더 `battery-demo-deploy` (또는 `battery-demo-deploy.zip`을 푼 폴더), GitHub 계정, Streamlit Cloud 계정(무료).

---

## 0. 먼저 알아둘 것

- 시연 버전은 **가상 데이터 전용**입니다. 실제 선수·구단·계약 정보는 들어 있지 않습니다.
- 앱이 켜질 때 시연 데이터(주인공 한도윤 포함)가 자동 생성됩니다. 서버가 재시작돼 파일이 사라져도 다시 만들어집니다.
- **AI 기능은 꺼져 있습니다.** API 키를 넣을 필요가 없고, 넣어도 사용하지 않습니다.
- 로그인이 없어서 링크를 아는 누구나 데이터를 바꿀 수 있습니다. 사이드바 **시연 데이터 초기화** 버튼으로 처음 상태로 되돌릴 수 있고, 서버 재시작 시에도 초기화됩니다.
- 무료 플랜은 한동안 접속이 없으면 앱이 잠듭니다. 발표 전에 미리 한 번 열어 깨워두세요.

## 1. GitHub 저장소 만들기

1. github.com에 로그인하고 오른쪽 위 **+ → New repository**를 누릅니다.
2. Repository name에 예: `battery-demo`를 입력합니다.
3. **Public**으로 둡니다(무료 Streamlit Cloud는 공개 저장소 기준). 가상 데이터만 있으므로 공개해도 됩니다.
4. "Add a README file"은 체크하지 않습니다(패키지에 이미 README가 있습니다).
5. **Create repository**를 누릅니다.

## 2. 파일 올리기

방법 A — 웹에서 올리기 (쉬움)

1. 만든 저장소 화면에서 **uploading an existing file** 링크를 누릅니다.
2. `battery-demo-deploy` 폴더 **안의 파일과 폴더 전부**를 끌어다 놓습니다.
   - 폴더 자체가 아니라 그 안의 내용물(`app.py`, `diamond_rep`, `views`, `requirements.txt` 등)이 저장소 맨 위에 와야 합니다.
   - `.streamlit` 폴더와 `.gitignore`처럼 점으로 시작하는 파일도 함께 올려야 합니다. 파일 탐색기에서 숨김 파일 표시를 켜세요.
   - `data` 폴더 안의 `.db` 파일은 올리지 않습니다(어차피 자동 생성되고, `.gitignore`가 막아줍니다).
3. 아래 **Commit changes**를 누릅니다.

방법 B — Git 명령어 (익숙한 경우)

```bash
cd battery-demo-deploy
git init
git add .
git commit -m "BATTERY demo deploy"
git branch -M main
git remote add origin https://github.com/<내계정>/battery-demo.git
git push -u origin main
```

## 3. Streamlit Cloud 연결하기

1. share.streamlit.io에 접속해 **GitHub 계정으로 로그인**합니다.
2. **Create app → Deploy a public app from GitHub**를 선택합니다.
3. Repository에 `<내계정>/battery-demo`, Branch에 `main`, Main file path에 `app.py`를 입력합니다.
4. **Advanced settings**를 열어 환경 변수(Secrets 또는 Environment variables)에 아래 한 줄을 넣습니다.

   ```toml
   BATTERY_DEMO = "1"
   ```

   사실 넣지 않아도 앱 기본값이 시연 모드라 그대로 동작합니다. 그래도 명시해두면 나중에 헷갈리지 않습니다.
   **API 키는 넣지 마세요.** 시연 버전은 키를 읽지 않습니다.
5. **Deploy**를 누르고 몇 분 기다립니다. 처음에는 패키지 설치 때문에 시간이 걸립니다.

## 4. 배포 후 확인 체크리스트

- [ ] 링크를 열면 사이드바에 "시연용 가상 데이터입니다" 안내가 보인다
- [ ] 대시보드에 오늘 확인할 것과 시스템 제안 3건(한도윤 재계약 검토 포함)이 뜬다
- [ ] 선수 분석에서 한도윤 리그 평균 비교 막대가 보인다
- [ ] AI 업무 요약 화면에 "시연 버전에서는 AI가 비활성화되어 있습니다" 안내가 뜬다
- [ ] 사이드바 **시연 데이터 초기화** 버튼을 눌러도 오류 없이 처음 상태로 돌아온다
- [ ] 다른 기기(휴대폰 등)에서도 링크가 열린다

## 5. 앱이 잠들었을 때

무료 플랜 앱은 접속이 없으면 잠들고, 다음 접속 때 깨우는 화면이 잠깐 나옵니다.

- 발표 **30분~1시간 전에** 링크를 한 번 열어 대시보드가 뜨는 것까지 확인하세요.
- 날짜 기준 데이터는 앱이 처음 켜질 때 만들어집니다. 며칠 잠들어 있다가 발표 당일 깨우면 그날 기준으로 새로 만들어지므로 날짜가 정확합니다.
- 오래 켜둔 상태로 날짜가 바뀌었다면 **시연 데이터 초기화** 버튼으로 그날 기준으로 다시 맞추세요.

## 6. 문제 생기면 볼 곳

- **앱이 안 켜지고 오류 화면이 나올 때**: Streamlit Cloud 앱 화면 오른쪽 아래 **Manage app → Logs**에서 마지막 오류 줄을 확인합니다. 대부분 파일 누락(`app.py`가 저장소 맨 위에 있는지)이나 `requirements.txt` 문제입니다.
- **데이터가 비어 보일 때**: 사이드바 **시연 데이터 초기화**를 눌러보세요. 그래도 안 되면 앱을 재시작(Manage app → Reboot)하면 시연 데이터가 다시 만들어집니다.
- **코드를 고쳤을 때**: GitHub 저장소에 수정 파일을 올리면 Streamlit Cloud가 자동으로 다시 배포합니다.
- **링크를 내리고 싶을 때**: Streamlit Cloud에서 앱을 삭제하거나, GitHub 저장소를 Private으로 바꾸면 됩니다.

## 7. 로컬에서 먼저 확인하고 싶다면

```bash
cd battery-demo-deploy
pip install -r requirements.txt
streamlit run app.py
```

그냥 실행하면 시연 모드로 켜집니다. 일반 모드는 `BATTERY_DEMO=0 streamlit run app.py`입니다.
