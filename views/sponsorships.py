"""스폰서 및 선수별 광고·후원 계약 관리."""
from datetime import date

import streamlit as st

from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep.constants import CURRENCIES, SPONSORSHIP_STATUSES, SPONSORSHIP_TYPES
from diamond_rep.ui import (
    empty_notice, filter_reset_button, flash, form_error, no_result_notice,
    player_select, required_hint, show_flash,
)


def render() -> None:
    t.section_title("스폰서십 관리", "선수별 광고·브랜드 협업 및 후원 계약을 관리합니다.")
    show_flash()


    def _date_value(value):
        return date.fromisoformat(value) if value else date.today()


    def _deal_form(prefix: str, defaults: dict | None = None):
        d = defaults or {}
        players = repo.list_players()
        sponsors = repo.list_sponsors()
        player_ids = [int(x) for x in players["player_id"].tolist()]
        player_labels = {int(r.player_id): f"{r.name} · {r.current_team or '소속 미정'}" for r in players.itertuples()}
        sponsor_ids = [int(x) for x in sponsors["sponsor_id"].tolist()]
        sponsor_labels = {int(r.sponsor_id): r.company_name for r in sponsors.itertuples()}
        required_hint()
        c1, c2 = st.columns(2)
        with c1:
            player_id = st.selectbox("선수 *", player_ids, index=player_ids.index(int(d["player_id"])) if d.get("player_id") in player_ids else 0,
                format_func=lambda x: player_labels[x], key=f"{prefix}_player")
            sponsor_id = st.selectbox("스폰서/기업 *", sponsor_ids, index=sponsor_ids.index(int(d["sponsor_id"])) if d.get("sponsor_id") in sponsor_ids else 0,
                format_func=lambda x: sponsor_labels[x], key=f"{prefix}_sponsor")
            deal_title = st.text_input("계약명 *", d.get("deal_title") or "", key=f"{prefix}_title")
            deal_type = st.selectbox("계약 유형", SPONSORSHIP_TYPES,
                index=SPONSORSHIP_TYPES.index(d["deal_type"]) if d.get("deal_type") in SPONSORSHIP_TYPES else 0, key=f"{prefix}_type")
            deal_status = st.selectbox("진행 상태", SPONSORSHIP_STATUSES,
                index=SPONSORSHIP_STATUSES.index(d["deal_status"]) if d.get("deal_status") in SPONSORSHIP_STATUSES else 0, key=f"{prefix}_status")
        with c2:
            start_date = st.date_input("계약 시작일", _date_value(d.get("start_date")), format="YYYY-MM-DD", key=f"{prefix}_start")
            end_date = st.date_input("계약 종료일", _date_value(d.get("end_date")), format="YYYY-MM-DD", key=f"{prefix}_end")
            amount = st.number_input("계약 금액 (선택)", min_value=0.0, value=float(d.get("deal_amount") or 0), step=100000.0, format="%.0f", key=f"{prefix}_amount")
            currency = st.selectbox("통화", CURRENCIES, index=CURRENCIES.index(d["currency"]) if d.get("currency") in CURRENCIES else 0, key=f"{prefix}_currency")
        deliverables = st.text_area("선수 제공 항목", d.get("deliverables") or "", placeholder="예: SNS 게시물 2건, 행사 참석 1회", key=f"{prefix}_deliverables")
        notes = st.text_area("계약 관련 메모", d.get("notes") or "", key=f"{prefix}_notes")
        return dict(player_id=player_id, sponsor_id=sponsor_id, deal_title=deal_title, deal_type=deal_type,
            deal_status=deal_status, start_date=start_date, end_date=end_date, deal_amount=amount or None,
            currency=currency if amount else None, deliverables=deliverables, notes=notes)

    tab_deals, tab_new_deal, tab_sponsors, tab_edit_deal = st.tabs(["광고·후원 계약", "계약 등록", "스폰서 관리", "계약 수정 / 삭제"])

    with tab_deals:
        summary = repo.sponsorship_summary()
        counts = summary["deal_counts"]
        t.kpi_row([
            dict(label="등록 스폰서", value=summary["sponsor_count"], icon="business", tone="info", sub="스폰서 디렉터리"),
            dict(label="체결 계약", value=counts["체결"], icon="verified", tone="success", sub=f"협상중 {counts['협상중']}건"),
            dict(label="완료 계약", value=counts["완료"], icon="task_alt", tone="info", sub=f"제안 {counts['제안']}건"),
        ])
        totals = summary["totals_by_currency"]
        if totals:
            t.note("체결·완료 계약 금액 (통화별 별도 집계): " + " · ".join(t.fmt_money(value, cur) for cur, value in totals.items()))
        f1, f2, f3 = st.columns([1, 1, 0.6])
        sponsor_ids = [None] + [int(x) for x in repo.list_sponsors()["sponsor_id"].tolist()]
        sponsor_names = {int(r.sponsor_id): r.company_name for r in repo.list_sponsors().itertuples()}
        sponsor_filter = f1.selectbox("스폰서", sponsor_ids, format_func=lambda x: "전체" if x is None else sponsor_names[x], key="deal_sponsor_filter")
        status_filter = f2.selectbox("계약 상태", [None, *SPONSORSHIP_STATUSES], format_func=lambda x: "전체" if x is None else x, key="deal_status_filter")
        with f3:
            st.write("")
            filter_reset_button({"deal_sponsor_filter": None, "deal_status_filter": None}, key="deal_reset")
        df = repo.list_sponsorship_deals(sponsor_id=sponsor_filter, status=status_filter)
        t.section_title("선수별 광고·후원 계약", f"총 {len(df)}건")
        if df.empty:
            if sponsor_filter or status_filter:
                no_result_notice("광고·후원 계약이")
            else:
                empty_notice("등록된 광고·후원 계약이 없습니다. '계약 등록' 탭에서 계약을 추가하세요.")
        else:
            display = df[["deal_title", "player_name", "sponsor_name", "deal_type", "start_date", "end_date", "deal_status", "deal_amount", "currency"]].rename(columns={
                "deal_title": "계약명", "player_name": "선수", "sponsor_name": "스폰서", "deal_type": "유형",
                "start_date": "시작일", "end_date": "종료일", "deal_status": "상태",
                "deal_amount": "계약 금액", "currency": "통화",
            })
            t.df_table(display)

    with tab_new_deal:
        if repo.list_players().empty:
            st.info("광고·후원 계약을 등록하려면 먼저 선수를 등록하세요.")
        elif repo.list_sponsors().empty:
            st.info("광고·후원 계약을 등록하려면 먼저 스폰서/기업을 등록하세요. 스폰서 관리 탭에서 등록할 수 있습니다.")
        else:
            with st.form("new_sponsorship_deal", clear_on_submit=True):
                data = _deal_form("new_deal")
                if st.form_submit_button("광고·후원 계약 등록", type="primary"):
                    try:
                        deal_id = repo.add_sponsorship_deal(data)
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash(f"광고·후원 계약을 등록했습니다. (ID {deal_id})")
                        st.rerun()

    with tab_sponsors:
        t.section_title("스폰서 디렉터리", f"등록 기업 {len(repo.list_sponsors())}곳")
        sponsors = repo.list_sponsors()
        if sponsors.empty:
            empty_notice("등록된 스폰서/기업이 없습니다. 아래 '신규 스폰서/기업 등록'에서 추가하세요.")
        else:
            display = sponsors[["company_name", "industry", "contact_name", "email", "phone", "deal_count"]].rename(columns={
                "company_name": "기업명", "industry": "업종", "contact_name": "담당자",
                "email": "이메일", "phone": "연락처", "deal_count": "계약 수",
            })
            t.df_table(display)
        with st.expander("신규 스폰서/기업 등록", expanded=False):
            with st.form("new_sponsor", clear_on_submit=True):
                c1, c2 = st.columns(2)
                with c1:
                    company_name = st.text_input("기업명 *")
                    industry = st.text_input("업종")
                    contact_name = st.text_input("담당자")
                with c2:
                    email = st.text_input("이메일")
                    phone = st.text_input("연락처")
                    website = st.text_input("웹사이트")
                notes = st.text_area("메모")
                if st.form_submit_button("스폰서 등록", type="primary"):
                    try:
                        sid = repo.add_sponsor(dict(company_name=company_name, industry=industry, contact_name=contact_name,
                            email=email, phone=phone, website=website, notes=notes))
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash(f"스폰서 '{company_name}'을(를) 등록했습니다. (ID {sid})")
                        st.rerun()
        sponsors = repo.list_sponsors()
        if not sponsors.empty:
            with st.expander("스폰서 정보 수정 / 삭제", expanded=False):
                labels = {int(r.sponsor_id): r.company_name for r in sponsors.itertuples()}
                sid = st.selectbox("스폰서 선택", list(labels), format_func=labels.get, key="edit_sponsor_id")
                sponsor = repo.get_sponsor(sid)
                with st.form(f"edit_sponsor_{sid}"):
                    company_name = st.text_input("기업명 *", sponsor.get("company_name") or "")
                    industry = st.text_input("업종", sponsor.get("industry") or "")
                    contact_name = st.text_input("담당자", sponsor.get("contact_name") or "")
                    email = st.text_input("이메일", sponsor.get("email") or "")
                    phone = st.text_input("연락처", sponsor.get("phone") or "")
                    website = st.text_input("웹사이트", sponsor.get("website") or "")
                    notes = st.text_area("메모", sponsor.get("notes") or "")
                    if st.form_submit_button("스폰서 정보 저장", type="primary"):
                        try:
                            repo.update_sponsor(sid, dict(company_name=company_name, industry=industry, contact_name=contact_name, email=email, phone=phone, website=website, notes=notes))
                        except ValueError as e:
                            form_error(e)
                        else:
                            flash("스폰서 정보를 수정했습니다.")
                            st.rerun()
                confirm = st.checkbox("스폰서 삭제에 동의합니다.", key=f"confirm_sponsor_delete_{sid}")
                if st.button("스폰서 삭제", disabled=not confirm, key=f"delete_sponsor_{sid}"):
                    try:
                        repo.delete_sponsor(sid)
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash("스폰서를 삭제했습니다.", "warning")
                        st.rerun()

    with tab_edit_deal:
        df = repo.list_sponsorship_deals()
        if df.empty:
            st.info("수정할 광고·후원 계약이 없습니다.")
        else:
            labels = {int(r.deal_id): f"#{r.deal_id} {r.player_name} · {r.sponsor_name} · {r.deal_title}" for r in df.itertuples()}
            deal_id = st.selectbox("수정할 계약", list(labels), format_func=labels.get, key="edit_sponsor_deal_id")
            deal = repo.get_sponsorship_deal(deal_id)
            with st.form(f"edit_sponsor_deal_{deal_id}"):
                data = _deal_form(f"edit_deal_{deal_id}", deal)
                if st.form_submit_button("계약 변경 사항 저장", type="primary"):
                    try:
                        repo.update_sponsorship_deal(deal_id, data)
                    except ValueError as e:
                        form_error(e)
                    else:
                        flash("광고·후원 계약을 수정했습니다.")
                        st.rerun()
            with st.expander("광고·후원 계약 삭제"):
                confirm = st.checkbox("삭제에 동의합니다.", key=f"confirm_deal_delete_{deal_id}")
                if st.button("계약 삭제", disabled=not confirm, key=f"delete_deal_{deal_id}"):
                    repo.delete_sponsorship_deal(deal_id)
                    flash("광고·후원 계약을 삭제했습니다.", "warning")
                    st.rerun()


if __name__ == "__main__":
    render()
