# 법령-공간 자동검토 MVP

이 디렉터리는 법령-공간 자동검토 MVP를 위한 첫 번째 표준 라이브러리 기반
Python 골격입니다.

이 MVP는 인허가 결정 시스템이 아니며 확정적 법률 판단을 하지 않습니다.
근거 조문, 계산 로그, 불확실성 표시, 사람 검토 필요 항목을 함께 보여주는
검토 후보 생성 도구입니다.

현재 범위:

- `legal_spatial` 아래 Python 패키지 골격.
- 필지, 근거 조문, 제한조건, 매스 시나리오, 검증 결과를 표현하는 실무형
  스키마와 데이터 모델.
- 건폐율, 용적률, 높이, 주차대수 수치 규칙을 검토하는 작은 승인 규칙엔진.
- 아직 GIS 기하 엔진, 법률 RAG, 법령 원문 자동 파싱은 포함하지 않습니다.

이 디렉터리에서 테스트 실행:

```bash
python -m unittest discover -s tests
```

이 디렉터리에서 샘플 JSON 리포트 출력:

```bash
python -m legal_spatial
```

이 디렉터리에서 정적 HTML 시각화 생성:

```bash
python -m legal_spatial.visualization --output visualizations/sample-report.html
```

실제 PNU 기반 대지정보 리포트 생성:

```bash
python -m legal_spatial.real_parcel --pnu 1168010100108080000
```

`VWORLD_API_KEY`가 현재 셸 환경변수에 있으면 VWorld 연속지적도 경계를 함께
조회합니다. 키 값은 리포트나 로그에 저장하지 않습니다.

키 파일을 명시적으로 읽어야 할 때는 다음처럼 실행합니다.

```bash
python -m legal_spatial.real_parcel --pnu 1168010100108080000 --env-file ../.env
```

기본 행정구역 샘플은 `resources/` 아래에 포함되어 있습니다. 별도 메타데이터를
사용할 때는 `LEGAL_KB_RESOURCE_ROOT` 환경변수로 루트를 지정합니다.

샘플에는 `REVIEW_NEEDED` 상태의 이격거리 규칙이 포함됩니다. 현재 MVP는
기하 조건 검토를 자동화하지 않기 때문입니다.
