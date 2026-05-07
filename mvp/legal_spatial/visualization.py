"""Static HTML visualization for the legal-spatial MVP sample report."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path
from typing import Any

from .sample_report import build_sample_report


def build_sample_report_html(report: Mapping[str, Any] | None = None) -> str:
    """Render the sample report as a self-contained HTML review board."""

    if report is None:
        report = build_sample_report()

    summary = report["summary"]
    parcel = report["parcel"]
    scenario = report["scenario"]
    results = report["results"]
    if not isinstance(summary, Mapping):
        raise TypeError("summary must be a mapping")
    if not isinstance(parcel, Mapping):
        raise TypeError("parcel must be a mapping")
    if not isinstance(scenario, Mapping):
        raise TypeError("scenario must be a mapping")
    if not isinstance(results, Sequence):
        raise TypeError("results must be a sequence")

    result_cards = "\n".join(_render_result_card(result) for result in results)
    notice = escape(str(report["notice"]))

    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>법령-공간 자동검토 MVP 리포트</title>
  <style>
    :root {{
      --ink: #17202a;
      --muted: #617083;
      --line: #d8dee6;
      --paper: #f7f8fa;
      --surface: #ffffff;
      --pass: #198754;
      --pass-bg: #e9f6ef;
      --fail: #bc3a2b;
      --fail-bg: #fdebea;
      --review: #8a5a00;
      --review-bg: #fff4d8;
      --accent: #1f6feb;
      --map: #e8edf3;
      --parcel: #ccd7e2;
      --buildable: #7ab7a8;
      --mass: #3d6f91;
    }}

    * {{
      box-sizing: border-box;
    }}

    body {{
      margin: 0;
      background: var(--paper);
      color: var(--ink);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.45;
    }}

    .page {{
      width: min(1180px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 32px 0 40px;
    }}

    header {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 24px;
      align-items: end;
      margin-bottom: 22px;
    }}

    h1, h2, h3, p {{
      margin: 0;
    }}

    h1 {{
      font-size: clamp(28px, 4vw, 48px);
      font-weight: 720;
      letter-spacing: 0;
    }}

    h2 {{
      font-size: 20px;
      font-weight: 700;
      letter-spacing: 0;
      margin-bottom: 14px;
    }}

    .subtitle {{
      color: var(--muted);
      margin-top: 8px;
      max-width: 760px;
    }}

    .reference {{
      border: 1px solid var(--line);
      background: var(--surface);
      border-radius: 8px;
      padding: 12px 14px;
      min-width: 220px;
    }}

    .reference span {{
      display: block;
      color: var(--muted);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}

    .reference strong {{
      display: block;
      margin-top: 4px;
      font-size: 18px;
    }}

    .notice {{
      border-left: 4px solid var(--accent);
      background: var(--surface);
      border-radius: 8px;
      padding: 14px 16px;
      margin-bottom: 22px;
      color: #334155;
    }}

    .overview {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 24px;
    }}

    .metric {{
      border: 1px solid var(--line);
      background: var(--surface);
      border-radius: 8px;
      padding: 16px;
      min-height: 106px;
    }}

    .metric .label {{
      color: var(--muted);
      font-size: 13px;
    }}

    .metric .value {{
      display: block;
      margin-top: 6px;
      font-size: 30px;
      font-weight: 760;
      letter-spacing: 0;
    }}

    .metric .sub {{
      display: block;
      margin-top: 6px;
      color: var(--muted);
      font-size: 13px;
    }}

    .main-grid {{
      display: grid;
      grid-template-columns: minmax(0, 1.05fr) minmax(360px, 0.95fr);
      gap: 20px;
      align-items: start;
    }}

    .panel {{
      border: 1px solid var(--line);
      background: var(--surface);
      border-radius: 8px;
      padding: 18px;
    }}

    .visual-stack {{
      display: grid;
      gap: 18px;
    }}

    .plan-view {{
      position: relative;
      overflow: hidden;
      height: 360px;
      border: 1px solid #cbd5e1;
      background:
        linear-gradient(90deg, rgba(255,255,255,0.72) 1px, transparent 1px),
        linear-gradient(0deg, rgba(255,255,255,0.72) 1px, transparent 1px),
        var(--map);
      background-size: 34px 34px;
      border-radius: 8px;
    }}

    .road {{
      position: absolute;
      background: #9aa7b4;
      border: 1px solid #818b96;
    }}

    .road-south {{
      left: -20px;
      right: -20px;
      bottom: 22px;
      height: 58px;
      transform: rotate(-3deg);
    }}

    .road-east {{
      top: -16px;
      right: 54px;
      width: 48px;
      bottom: 0;
      transform: rotate(8deg);
    }}

    .parcel-shape {{
      position: absolute;
      left: 94px;
      top: 48px;
      width: 310px;
      height: 238px;
      background: var(--parcel);
      border: 2px solid #52697d;
      clip-path: polygon(18% 0, 100% 11%, 86% 100%, 0 86%);
    }}

    .setback-zone {{
      position: absolute;
      left: 126px;
      top: 78px;
      width: 242px;
      height: 180px;
      background: rgba(255, 255, 255, 0.42);
      border: 2px dashed #6b7785;
      clip-path: polygon(17% 0, 100% 11%, 86% 100%, 0 86%);
    }}

    .buildable {{
      position: absolute;
      left: 158px;
      top: 106px;
      width: 182px;
      height: 126px;
      background: rgba(122, 183, 168, 0.86);
      border: 2px solid #267161;
      clip-path: polygon(13% 0, 100% 12%, 84% 100%, 0 83%);
    }}

    .footprint {{
      position: absolute;
      left: 184px;
      top: 130px;
      width: 132px;
      height: 78px;
      background: rgba(61, 111, 145, 0.9);
      border: 2px solid #24495f;
      clip-path: polygon(10% 0, 100% 13%, 86% 100%, 0 83%);
    }}

    .map-label {{
      position: absolute;
      padding: 5px 7px;
      background: rgba(255, 255, 255, 0.9);
      border: 1px solid var(--line);
      border-radius: 6px;
      color: #334155;
      font-size: 12px;
      white-space: nowrap;
    }}

    .label-parcel {{ left: 96px; top: 28px; }}
    .label-buildable {{ left: 222px; top: 236px; }}
    .label-road {{ right: 28px; bottom: 88px; }}

    .legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px 14px;
      margin-top: 12px;
      color: var(--muted);
      font-size: 13px;
    }}

    .legend span {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }}

    .swatch {{
      width: 12px;
      height: 12px;
      border-radius: 3px;
      display: inline-block;
      border: 1px solid rgba(0, 0, 0, 0.18);
    }}

    .swatch.parcel {{ background: var(--parcel); }}
    .swatch.buildable {{ background: var(--buildable); }}
    .swatch.mass {{ background: var(--mass); }}
    .swatch.review {{ background: var(--review-bg); }}

    .mass-view {{
      height: 320px;
      display: grid;
      grid-template-columns: 1fr;
      place-items: center;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      background: #eef2f6;
      overflow: hidden;
      perspective: 780px;
    }}

    .mass-stage {{
      position: relative;
      width: 300px;
      height: 220px;
      transform: rotateX(58deg) rotateZ(-34deg);
      transform-style: preserve-3d;
    }}

    .base-plane {{
      position: absolute;
      inset: 30px 20px 26px 12px;
      background: rgba(122, 183, 168, 0.5);
      border: 2px solid #2f7d6d;
      transform: translateZ(0);
    }}

    .tower {{
      position: absolute;
      left: 72px;
      top: 58px;
      width: 126px;
      height: 86px;
      transform-style: preserve-3d;
      transform: translateZ(88px);
    }}

    .face {{
      position: absolute;
      background: var(--mass);
      border: 1px solid #24495f;
      opacity: 0.96;
    }}

    .top {{
      inset: 0;
      background: #5989ad;
    }}

    .side-a {{
      left: 0;
      top: 86px;
      width: 126px;
      height: 88px;
      transform-origin: top;
      transform: rotateX(-90deg);
      background: #2d5877;
    }}

    .side-b {{
      left: 126px;
      top: 0;
      width: 88px;
      height: 86px;
      transform-origin: left;
      transform: rotateY(90deg);
      background: #315f80;
    }}

    .caption {{
      margin-top: 10px;
      color: var(--muted);
      font-size: 13px;
    }}

    .facts {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
      margin-top: 12px;
    }}

    .fact {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px;
      background: #fbfcfd;
    }}

    .fact span {{
      display: block;
      color: var(--muted);
      font-size: 12px;
    }}

    .fact strong {{
      display: block;
      margin-top: 4px;
      font-size: 17px;
    }}

    .rules {{
      display: grid;
      gap: 12px;
    }}

    .rule-card {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px;
      background: #fbfcfd;
    }}

    .rule-head {{
      display: flex;
      align-items: start;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 10px;
    }}

    .rule-id {{
      font-weight: 720;
      overflow-wrap: anywhere;
    }}

    .status {{
      flex: 0 0 auto;
      border-radius: 999px;
      padding: 4px 8px;
      font-size: 12px;
      font-weight: 700;
    }}

    .status-pass {{
      color: var(--pass);
      background: var(--pass-bg);
    }}

    .status-fail {{
      color: var(--fail);
      background: var(--fail-bg);
    }}

    .status-review-needed {{
      color: var(--review);
      background: var(--review-bg);
    }}

    .bar {{
      height: 10px;
      border-radius: 999px;
      background: #e5eaf0;
      overflow: hidden;
      margin: 8px 0 8px;
    }}

    .bar span {{
      display: block;
      height: 100%;
      border-radius: inherit;
      background: var(--accent);
    }}

    .rule-card.status-pass-card .bar span {{ background: var(--pass); }}
    .rule-card.status-fail-card .bar span {{ background: var(--fail); }}
    .rule-card.status-review-needed-card .bar span {{ background: var(--review); }}

    .numbers {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      color: var(--muted);
      font-size: 13px;
    }}

    .calc {{
      margin-top: 10px;
      color: #334155;
      font-size: 13px;
      overflow-wrap: anywhere;
    }}

    .message {{
      margin-top: 8px;
      color: var(--muted);
      font-size: 13px;
    }}

    @media (max-width: 900px) {{
      header,
      .main-grid,
      .overview {{
        grid-template-columns: 1fr;
      }}

      .reference {{
        min-width: 0;
      }}

      .facts {{
        grid-template-columns: 1fr;
      }}
    }}
  </style>
</head>
<body>
  <main class="page">
    <header>
      <div>
        <h1>법령-공간 자동검토 MVP 리포트</h1>
        <p class="subtitle">선택 필지에 적용되는 법규 조건을 계산하고, 2D 가능 영역과 3D 가능 매스를 개념적으로 보여주는 샘플 결과입니다.</p>
      </div>
      <div class="reference">
        <span>검토 기준일</span>
        <strong>{_value(parcel, "reference_date")}</strong>
      </div>
    </header>

    <p class="notice">{notice}</p>

    <section class="overview" aria-label="검토 요약">
      {_render_metric("통과", summary.get("pass"), "자동 수치 검토를 만족한 규칙")}
      {_render_metric("위반 후보", summary.get("fail"), "설계 수정 또는 추가 검토가 필요한 규칙")}
      {_render_metric("검토 필요", summary.get("review_needed"), "사람 검토로 보류한 규칙")}
      {_render_metric("차단 항목", summary.get("blocking"), "위반 후보와 사람 검토 필요 항목")}
    </section>

    <section class="main-grid">
      <div class="visual-stack">
        <section class="panel">
          <h2>2D 가능 영역</h2>
          <div class="plan-view" aria-label="개념적 필지 투영도">
            <div class="road road-south"></div>
            <div class="road road-east"></div>
            <div class="parcel-shape"></div>
            <div class="setback-zone"></div>
            <div class="buildable"></div>
            <div class="footprint"></div>
            <div class="map-label label-parcel">필지 경계</div>
            <div class="map-label label-buildable">개념적 가능 영역</div>
            <div class="map-label label-road">도로 경계</div>
          </div>
          <div class="legend">
            <span><i class="swatch parcel"></i> 필지</span>
            <span><i class="swatch review"></i> 이격거리 검토 구간</span>
            <span><i class="swatch buildable"></i> 가능 영역</span>
            <span><i class="swatch mass"></i> 선택 건축면</span>
          </div>
          <p class="caption">이 도면은 샘플 시각화이며 실제 지적도 기하가 아닙니다. 현재 MVP에서는 이격거리 기하 조건을 사람 검토 필요 항목으로 표시합니다.</p>
        </section>

        <section class="panel">
          <h2>3D 가능 매스</h2>
          <div class="mass-view" aria-label="개념적 3D 건축 가능 매스">
            <div class="mass-stage">
              <div class="base-plane"></div>
              <div class="tower">
                <div class="face top"></div>
                <div class="face side-a"></div>
                <div class="face side-b"></div>
              </div>
            </div>
          </div>
          <p class="caption">이 매스는 샘플 건축면적, 연면적, 높이 값을 사용합니다. 실제 기하 생성은 후속 GIS 단계에서 수행합니다.</p>
        </section>
      </div>

      <div class="visual-stack">
        <section class="panel">
          <h2>필지 및 매스 정보</h2>
          <div class="facts">
            {_render_fact("필지고유번호", _value(parcel, "pnu"))}
            {_render_fact("행정구역 코드", _value(parcel, "admin_code"))}
            {_render_fact("대지면적", f"{_value(parcel, 'area_m2')} ㎡")}
            {_render_fact("매스 코드", _value(scenario, "mass_id"))}
            {_render_fact("건축면적", f"{_value(scenario, 'building_area_m2')} ㎡")}
            {_render_fact("연면적", f"{_value(scenario, 'gross_floor_area_m2')} ㎡")}
            {_render_fact("높이", f"{_value(scenario, 'height_m')} m")}
            {_render_fact("주차대수", f"{_value(scenario, 'parking_spaces')} 대")}
          </div>
        </section>

        <section class="panel">
          <h2>법규 검토 결과</h2>
          <div class="rules">
            {result_cards}
          </div>
        </section>
      </div>
    </section>
  </main>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    """Write the sample visualization HTML to disk."""

    parser = argparse.ArgumentParser(
        prog="python -m legal_spatial.visualization",
        description="법령-공간 자동검토 MVP 샘플 리포트를 정적 HTML로 저장합니다.",
    )
    parser.add_argument(
        "--output",
        default="visualizations/sample-report.html",
        help="저장할 HTML 경로입니다. 기본값은 visualizations/sample-report.html 입니다.",
    )
    args = parser.parse_args(argv)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(build_sample_report_html(), encoding="utf-8")
    print(output_path)
    return 0


def _render_metric(label: str, value: object, sub: str) -> str:
    return f"""<div class="metric">
        <span class="label">{escape(label)}</span>
        <strong class="value">{escape(str(value))}</strong>
        <span class="sub">{escape(sub)}</span>
      </div>"""


def _render_fact(label: str, value: object) -> str:
    return f"""<div class="fact">
        <span>{escape(label)}</span>
        <strong>{escape(str(value))}</strong>
      </div>"""


def _render_result_card(result: object) -> str:
    if not isinstance(result, Mapping):
        raise TypeError("each result must be a mapping")

    status = str(result["status"])
    status_class = status.lower().replace("_", "-")
    status_label = _status_label(status)
    measured = _number(result.get("measured_value"))
    limit = _number(result.get("limit_value"))
    width = _bar_width(measured, limit)
    unit = escape(str(result.get("unit", "")))
    message = result.get("message")
    message_html = f'<p class="message">{escape(str(message))}</p>' if message else ""

    return f"""<article class="rule-card status-{status_class}-card">
        <div class="rule-head">
          <div>
            <div class="rule-id">{escape(_rule_label(str(result["rule_id"])))}</div>
            <div class="message">규칙 코드: {escape(str(result["rule_id"]))}</div>
          </div>
          <div class="status status-{status_class}">{escape(status_label)}</div>
        </div>
        <div class="bar" aria-label="측정값과 기준값 비교">
          <span style="width: {width:.1f}%"></span>
        </div>
        <div class="numbers">
          <span>측정값: {measured:g} {unit}</span>
          <span>기준값: {limit:g} {unit}</span>
        </div>
        <p class="calc">계산 로그: {escape(str(result["calculation_log"]))}</p>
        <p class="calc">근거 조문: {escape(str(result["evidence_article_id"]))}</p>
        {message_html}
      </article>"""


def _value(source: Mapping[Any, Any], key: str) -> str:
    return escape(str(source.get(key, "")))


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        return 0.0
    return float(value)


def _bar_width(measured: float, limit: float) -> float:
    if limit <= 0:
        return 0.0
    return max(0.0, min(100.0, measured / limit * 100.0))


def _status_label(status: str) -> str:
    return {
        "PASS": "통과",
        "FAIL": "위반 후보",
        "REVIEW_NEEDED": "검토 필요",
    }.get(status, status)


def _rule_label(rule_id: str) -> str:
    return {
        "sample_bcr_max": "건폐율 상한",
        "sample_far_max": "용적률 상한",
        "sample_height_max": "최고높이 상한",
        "sample_parking_min": "주차대수 하한",
        "sample_setback_review": "대지 안의 공지 검토",
    }.get(rule_id, rule_id)


if __name__ == "__main__":
    raise SystemExit(main())
