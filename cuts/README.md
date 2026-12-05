# `cuts/` — 웹툰 컷 이미지 입력 폴더

이 폴더에 웹툰 컷 이미지들을 **파일명 순서대로**(`01.png`, `02.png`, `03.png` …) 넣은 뒤, 루트 디렉터리에서 아래 명령어 한 줄만 실행하면 자동으로 감정 더빙 웹툰 사이트(`output/index.html`)가 생성됩니다.

```bash
python dub_webtoon.py
```

- 지원 형식: `.png`, `.jpg`, `.jpeg`, `.webp`
- 별도 오리지널 샘플 5컷으로 바로 테스트하려면:
  ```bash
  python dub_webtoon.py --panels ./sample_panels --out ./output_sample
  ```
- **저작권 안전:** `.gitignore`가 `cuts/` 안의 모든 이미지 파일을 자동 제외하므로, 로컬 테스트용 웹툰 이미지가 실수로 GitHub에 올라가지 않습니다.
