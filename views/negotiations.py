"""구단 협상 등록·제안 이력·최종 계약 연결 (v0.6.5)."""
from datetime import date

import pandas as pd
import streamlit as st

from diamond_rep import negotiations as ng
from diamond_rep import repository as repo
from diamond_rep import theme as t
from diamond_rep.ui import empty_notice, filter_reset_button, no_result_notice, required_hint


def render() -> None:
    CURRENCY_BY_LEAGUE = {"KBO": "KRW", "NPB": "JPY", "MLB": "USD"}


    def _money(value, currency):
        if value is None or pd.isna(value):
            return "-"
        return t.fmt_money(float(value), currency)


    def _valuation_label(row):
        return (
            f"{int(row['season_year'])}시즌 · {row['role_group']} · "
            f"기준 {_money(row['estimate_base'], row['currency'])} · "
            f"{row['created_at']}"
        )


    t.section_title(
        "구단 협상 관리",
        "구단 제안과 에이전시 역제안을 기록하고, 계약 성사 결과를 기존 계약 관리에 연결합니다.",
    )
    st.info(
        "협상 제안은 실제 계약과 별도로 보관됩니다. 포트폴리오 시연을 위한 가상 협상 사례에는 "
        "DEMO 표시가 붙어 있으며, 실제 구단 제안이나 계약 기록으로 사용하면 안 됩니다. "
        "계약 성사 후에는 담당자가 최종 조건을 확인한 뒤 기존 계약 관리에 연결할 수 있습니다."
    )

    players = repo.list_players()
    if players.empty:
        st.warning("협상을 등록할 선수가 없습니다. 먼저 선수 관리에서 선수를 등록하세요.")
        t.safe_page_link("views/agency_management.py", label="에이전시 관리로 이동", icon=":material/groups:")
        return

    all_negotiations = ng.list_negotiations()
    active_count = int(all_negotiations["status"].isin(ng.OPEN_STATUSES).sum()) if not all_negotiations.empty else 0
    signed_count = int((all_negotiations["status"] == "계약 성사").sum()) if not all_negotiations.empty else 0
    closed_count = int((all_negotiations["status"] == "결렬").sum()) if not all_negotiations.empty else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("전체 협상", f"{len(all_negotiations)}건")
    k2.metric("진행·보류", f"{active_count}건")
    k3.metric("계약 성사", f"{signed_count}건")
    k4.metric("결렬", f"{closed_count}건")

    tab_overview, tab_new, tab_detail = st.tabs(["협상 현황", "협상 등록", "협상 상세 및 결과"])

    with tab_overview:
        t.section_title("협상 목록")
        f1, f2, f3 = st.columns([2, 1, 1])
        search = f1.text_input("선수 또는 구단 검색", key="neg_search")
        status_filter = f2.selectbox("진행 상태", ["전체", *ng.NEGOTIATION_STATUSES], key="neg_status_filter")
        with f3:
            st.write("")
            filter_reset_button({"neg_search": "", "neg_status_filter": "전체"}, key="neg_reset")
        visible = ng.list_negotiations(
            status=None if status_filter == "전체" else status_filter,
            search=search,
        )
        st.caption(f"{len(visible)}건 표시")
        if visible.empty:
            if search or status_filter != "전체":
                no_result_notice("협상 기록이")
            else:
                empty_notice("등록된 협상 기록이 없습니다. '협상 등록' 탭에서 새 협상을 시작하세요.")
        else:
            # B안 단계별 보드 (드래그 이동은 Streamlit 특성상 제공하지 않음)
            def _deal(row, tone):
                offers = ng.list_offers(int(row["negotiation_id"]))
                latest = offers.iloc[-1] if not offers.empty else None
                amount = f"연 {_money(latest['annual_amount'], row['currency'])}" if latest is not None else None
                cond_parts = []
                if latest is not None:
                    cond_parts.append(f"{latest['proposer']} 제안 · {int(latest['contract_years'])}년")
                if "DEMO-NEG-V084-" in str(row.get("notes") or ""):
                    cond_parts.append("가상 데모")
                next_action = f"담당 {row['assigned_agent']}" if row.get("assigned_agent") else None
                return t.deal_card(
                    row.get("player_name"), row.get("portrait_key"),
                    f"{row.get('club_name')} · {row.get('league')}",
                    amount, cond=" · ".join(cond_parts) or None,
                    next_action=next_action, tone=tone,
                )

            records = t.records(visible)
            t.negotiation_board([
                ("협상 진행 중", [_deal(r, "gold") for r in records if r["status"] == "진행 중"]),
                ("보류", [_deal(r, "navy") for r in records if r["status"] == "보류"]),
                ("계약 성사 · 결렬",
                 [_deal(r, "green" if r["status"] == "계약 성사" else "muted")
                  for r in records if r["status"] in ("계약 성사", "결렬")]),
            ])
            st.caption("협상 상세 확인과 제안 추가, 상태 변경은 '협상 상세 및 결과' 탭에서 할 수 있습니다.")

    with tab_new:
        t.section_title("새 협상 등록")
        player_ids = players["player_id"].astype(int).tolist()
        player_id = st.selectbox(
            "협상 대상 선수", player_ids,
            format_func=lambda value: (
                f"{players.loc[players['player_id'] == value, 'name'].iloc[0]} · "
                f"{players.loc[players['player_id'] == value, 'league'].iloc[0] or '리그 미지정'} · "
                f"{players.loc[players['player_id'] == value, 'agency_status'].iloc[0]}"
            ),
            key="new_neg_player",
        )
        player = repo.get_player(int(player_id))
        league = str(player.get("league") or "기타")
        default_currency = CURRENCY_BY_LEAGUE.get(league, "KRW")
        saved_valuations = ng.list_player_valuations(int(player_id))
        currency_options = ["KRW", "JPY", "USD"]
        currency = st.selectbox(
            "협상 통화", currency_options, index=currency_options.index(default_currency),
            help="KBO는 원화, NPB는 엔화, MLB는 달러를 기본값으로 선택합니다.",
            key="new_neg_currency",
        )
        compatible_valuations = saved_valuations.loc[saved_valuations["currency"] == currency] if not saved_valuations.empty else saved_valuations
        valuation_ids = [None]
        valuation_ids.extend(compatible_valuations["valuation_id"].astype(int).tolist() if not compatible_valuations.empty else [])
        valuation_id = st.selectbox(
            "연결할 저장된 선수 가치평가 (선택)", valuation_ids,
            format_func=lambda value: "가치평가 연결 안 함" if value is None else _valuation_label(
                compatible_valuations.loc[compatible_valuations["valuation_id"] == value].iloc[0]
            ),
            key="new_neg_valuation",
        )
        if not compatible_valuations.empty:
            st.caption("선택한 가치평가의 금액은 협상 등록 시점의 참고 자료로 별도 저장됩니다. 나중에 평가 자료가 변경되어도 이 기록은 바뀌지 않습니다.")

        agents = repo.list_agents()
        agent_names = [""] + (agents["name"].tolist() if not agents.empty else [])
        with st.form("create_negotiation_form", clear_on_submit=True):
            a1, a2, a3 = st.columns(3)
            required_hint()
            club_name = a1.text_input("협상 구단 *", placeholder="예: 서울 다이아몬즈")
            start_date = a2.date_input("협상 시작일", value=date.today())
            target_season = a3.number_input("대상 계약 시즌", min_value=1900, max_value=date.today().year + 5, value=date.today().year, step=1)
            a4, a5 = st.columns(2)
            assigned_agent = a4.selectbox("담당 에이전트", agent_names, format_func=lambda value: value or "담당자 미지정")
            target_amount = a5.number_input(
                f"에이전시 희망 연봉 ({currency})", min_value=0.0, value=0.0,
                step=1_000_000.0 if currency == "KRW" else 100_000.0, format="%.0f",
                help="선택 입력입니다. 0으로 두면 저장하지 않습니다.",
            )
            minimum_amount = st.number_input(
                f"내부 검토 최저 연봉 ({currency})", min_value=0.0, value=0.0,
                step=1_000_000.0 if currency == "KRW" else 100_000.0, format="%.0f",
                help="에이전시 내부 참고용이며 구단에 전달되는 값이 아닙니다.",
            )
            notes = st.text_area("협상 메모", placeholder="협상 배경, 선수 측 우선 조건, 구단과 확인할 사항")
            submit = st.form_submit_button("협상 등록", type="primary", use_container_width=True)
            if submit:
                try:
                    negotiation_id = ng.create_negotiation({
                        "player_id": int(player_id), "club_name": club_name, "league": league,
                        "currency": currency, "start_date": start_date,
                        "target_season": int(target_season), "assigned_agent": assigned_agent,
                        "valuation_id": valuation_id, "target_amount": target_amount,
                        "minimum_amount": minimum_amount, "notes": notes,
                    })
                    st.success(f"협상 #{negotiation_id}을 등록했습니다.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

    with tab_detail:
        t.section_title("협상 상세 및 제안 기록")
        current = ng.list_negotiations()
        if current.empty:
            st.info("등록된 협상이 없습니다. 먼저 '협상 등록' 탭에서 협상을 시작하세요.")
        else:
            ids = current["negotiation_id"].astype(int).tolist()
            selected_id = st.selectbox(
                "확인할 협상", ids,
                format_func=lambda value: (
                    f"#{value} · "
                    f"{current.loc[current['negotiation_id'] == value, 'player_name'].iloc[0]} / "
                    f"{current.loc[current['negotiation_id'] == value, 'club_name'].iloc[0]} · "
                    f"{current.loc[current['negotiation_id'] == value, 'status'].iloc[0]}"
                ),
                key="selected_negotiation_id",
            )
            negotiation = ng.get_negotiation(int(selected_id))
            offers = ng.list_offers(int(selected_id))
            events = ng.list_events(int(selected_id))
            currency = negotiation["currency"]

            st.markdown(f"### {negotiation['player_name']} · {negotiation['club_name']}")
            if "DEMO-NEG-V084-" in str(negotiation.get("notes") or ""):
                st.warning("DEMO · 포트폴리오 시연용 가상 협상 데이터입니다. 실제 구단 협상·제안이 아닙니다.")
            detail_items = [
                ("리그", t.esc(negotiation["league"])),
                ("협상 시작일", t.esc(t.fmt_date(negotiation["start_date"]))),
                ("담당 에이전트", t.esc(negotiation.get("assigned_agent")) or "미지정"),
                ("협상 상태", t.status_badge(negotiation["status"])),
            ]
            if negotiation.get("target_amount") or negotiation.get("minimum_amount"):
                detail_items += [
                    ("에이전시 희망 연봉", t.esc(_money(negotiation.get("target_amount"), currency))),
                    ("내부 검토 최저선", t.esc(_money(negotiation.get("minimum_amount"), currency)) + " (내부 참고용)"),
                ]
            t.card("협상 기본 정보", t.info_grid(detail_items))
            if negotiation.get("valuation_base"):
                v1, v2, v3 = st.columns(3)
                v1.metric("가치평가 하한", _money(negotiation["valuation_low"], currency))
                v2.metric("가치평가 기준", _money(negotiation["valuation_base"], currency))
                v3.metric("가치평가 상한", _money(negotiation["valuation_high"], currency))
                t.note(
                    f"협상 당시 평가 자료: {negotiation.get('valuation_season_year') or '-'}시즌 · "
                    f"{negotiation.get('valuation_role_group') or '-'} · "
                    f"{negotiation.get('valuation_comparable_count') or 0}건 비교자료 · "
                    f"{negotiation.get('valuation_evidence_label') or '자료 구분 미기재'} · "
                    f"신뢰도 {negotiation.get('valuation_confidence_label') or '미기재'}"
                )
            else:
                t.note("이 협상에는 연결된 선수 가치평가가 없습니다.")

            t.section_title("제안 이력")
            if offers.empty:
                st.info("아직 기록된 제안이 없습니다.")
            else:
                offer_display = offers[[
                    "sequence_no", "proposal_date", "proposer", "annual_amount", "contract_years",
                    "guaranteed_amount", "signing_bonus", "conditions", "notes",
                ]].copy()
                offer_display.columns = ["순서", "제안일", "제안 주체", "연간 금액", "기간(년)", "보장 금액", "계약금", "조건", "메모"]
                for col in ("연간 금액", "보장 금액", "계약금"):
                    source_col = {"연간 금액": "annual_amount", "보장 금액": "guaranteed_amount", "계약금": "signing_bonus"}[col]
                    offer_display[col] = offers[source_col].apply(lambda value: _money(value, currency))
                t.df_table(offer_display)
                latest = offers.iloc[-1]
                t.note(
                    f"가장 최근 제안: {latest['proposer']} · "
                    f"{_money(latest['annual_amount'], currency)} / 연 · {int(latest['contract_years'])}년"
                )

            if negotiation["status"] not in ng.CLOSED_STATUSES:
                with st.expander("새 제안 추가", expanded=offers.empty):
                    with st.form(f"add_offer_form_{selected_id}", clear_on_submit=True):
                        o1, o2, o3 = st.columns(3)
                        proposal_date = o1.date_input("제안일", value=date.today(), key=f"offer_date_{selected_id}")
                        proposer = o2.selectbox("제안 주체", ng.PROPOSERS, key=f"offer_proposer_{selected_id}")
                        annual_amount = o3.number_input(
                            f"연간 제안 금액 ({currency})", min_value=1.0, value=1.0,
                            step=1_000_000.0 if currency == "KRW" else 100_000.0,
                            format="%.0f", key=f"offer_amount_{selected_id}",
                        )
                        o4, o5, o6 = st.columns(3)
                        years = o4.number_input("계약 기간(년)", min_value=1, max_value=15, value=1, step=1, key=f"offer_years_{selected_id}")
                        guaranteed = o5.number_input(
                            f"보장 금액 ({currency}) · 선택", min_value=0.0, value=0.0,
                            step=1_000_000.0 if currency == "KRW" else 100_000.0,
                            format="%.0f", key=f"offer_guaranteed_{selected_id}",
                        )
                        bonus = o6.number_input(
                            f"계약금 ({currency}) · 선택", min_value=0.0, value=0.0,
                            step=1_000_000.0 if currency == "KRW" else 100_000.0,
                            format="%.0f", key=f"offer_bonus_{selected_id}",
                        )
                        conditions = st.text_area("주요 조건", placeholder="예: 옵션, 인센티브, 역할, 바이아웃 조건", key=f"offer_conditions_{selected_id}")
                        offer_notes = st.text_area("제안 메모", placeholder="협상 과정에서 확인한 내용", key=f"offer_notes_{selected_id}")
                        add_offer = st.form_submit_button("제안 이력 저장", type="primary", use_container_width=True)
                        if add_offer:
                            try:
                                ng.add_offer(int(selected_id), {
                                    "proposal_date": proposal_date, "proposer": proposer,
                                    "annual_amount": annual_amount, "contract_years": int(years),
                                    "guaranteed_amount": guaranteed, "signing_bonus": bonus,
                                    "conditions": conditions, "notes": offer_notes,
                                })
                                st.success("새 제안을 이력에 추가했습니다.")
                                st.rerun()
                            except ValueError as exc:
                                st.error(str(exc))

            if not offers.empty and negotiation["status"] not in ng.CLOSED_STATUSES:
                with st.expander("입력한 제안 기록 삭제"):
                    offer_choices = offers["offer_id"].astype(int).tolist()
                    delete_id = st.selectbox(
                        "삭제할 제안", offer_choices,
                        format_func=lambda value: (
                            f"제안 #{int(offers.loc[offers['offer_id'] == value, 'sequence_no'].iloc[0])} · "
                            f"{offers.loc[offers['offer_id'] == value, 'proposer'].iloc[0]} · "
                            f"{_money(offers.loc[offers['offer_id'] == value, 'annual_amount'].iloc[0], currency)}"
                        ), key=f"delete_offer_id_{selected_id}",
                    )
                    confirm_delete = st.checkbox("선택한 제안 이력을 삭제하는 데 동의합니다.", key=f"confirm_delete_offer_{selected_id}")
                    if st.button("선택 제안 삭제", disabled=not confirm_delete, key=f"delete_offer_button_{selected_id}"):
                        try:
                            ng.delete_offer(int(delete_id))
                            st.success("제안 이력을 삭제했습니다.")
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))

            t.section_title("협상 결과")
            with st.form(f"negotiation_result_form_{selected_id}"):
                current_status = negotiation["status"]
                status = st.selectbox(
                    "협상 상태", ng.NEGOTIATION_STATUSES,
                    index=ng.NEGOTIATION_STATUSES.index(current_status), key=f"neg_result_status_{selected_id}",
                )
                r1, r2 = st.columns(2)
                final_amount = r1.number_input(
                    f"최종 연간 계약 금액 ({currency})", min_value=0.0,
                    value=float(negotiation.get("final_amount") or 0.0),
                    step=1_000_000.0 if currency == "KRW" else 100_000.0,
                    format="%.0f", key=f"neg_final_amount_{selected_id}",
                )
                final_years = r2.number_input(
                    "최종 계약 기간(년)", min_value=1, max_value=15,
                    value=int(negotiation.get("final_contract_years") or 1), step=1,
                    key=f"neg_final_years_{selected_id}",
                )
                r3, r4 = st.columns(2)
                final_start = r3.text_input(
                    "최종 계약 시작일 (YYYY-MM-DD)", value=negotiation.get("final_start_date") or "",
                    key=f"neg_final_start_{selected_id}",
                )
                final_end = r4.text_input(
                    "최종 계약 종료일 (YYYY-MM-DD)", value=negotiation.get("final_end_date") or "",
                    key=f"neg_final_end_{selected_id}",
                )
                outcome_notes = st.text_area(
                    "협상 결과 메모", value=negotiation.get("outcome_notes") or "",
                    placeholder="성사 또는 결렬 사유, 합의된 주요 조건 등",
                    key=f"neg_outcome_notes_{selected_id}",
                )
                save_result = st.form_submit_button("협상 결과 저장", type="primary", use_container_width=True)
                if save_result:
                    try:
                        ng.update_negotiation(int(selected_id), {
                            "status": status, "final_amount": final_amount,
                            "final_contract_years": int(final_years),
                            "final_start_date": final_start.strip() or None,
                            "final_end_date": final_end.strip() or None,
                            "outcome_notes": outcome_notes,
                        })
                        st.success("협상 결과를 저장했습니다.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

            negotiation = ng.get_negotiation(int(selected_id))
            if negotiation.get("final_amount") and negotiation.get("valuation_base"):
                diff = float(negotiation["final_amount"]) - float(negotiation["valuation_base"])
                pct = diff / float(negotiation["valuation_base"]) * 100
                c1, c2 = st.columns(2)
                c1.metric("최종 연봉", _money(negotiation["final_amount"], currency))
                c2.metric("가치평가 기준 대비", f"{pct:+.1f}%", delta=_money(diff, currency))
                t.note("가치평가 기준과 최종 계약 금액의 차이입니다. 비교 결과가 가치평가 방식의 정확도를 자동으로 증명하는 것은 아닙니다.")

            if negotiation["status"] == "계약 성사":
                if negotiation.get("linked_contract_id"):
                    st.success(f"기존 계약 관리의 계약 #{int(negotiation['linked_contract_id'])}에 연결되어 있습니다.")
                    t.safe_page_link("views/player_analysis.py", label="선수 분석에서 확인", icon=":material/description:")
                else:
                    st.warning("협상은 성사 상태입니다. 최종 금액과 계약 시작일·종료일을 확인한 뒤 기존 계약 관리에 등록할 수 있습니다.")
                    can_link = bool(negotiation.get("final_amount") and negotiation.get("final_start_date") and negotiation.get("final_end_date"))
                    if st.button("기존 계약 관리에 선수-구단 계약 등록", type="primary", disabled=not can_link, key=f"link_contract_{selected_id}"):
                        try:
                            contract_id = ng.create_linked_contract(int(selected_id))
                            st.success(f"계약 #{contract_id}를 기존 계약 관리에 등록했습니다.")
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))

            t.section_title("협상 변경 기록")
            if events.empty:
                t.note("변경 기록이 없습니다.")
            else:
                event_display = events[["event_date", "event_type", "description"]].copy()
                event_display.columns = ["날짜", "구분", "내용"]
                t.df_table(event_display)


if __name__ == "__main__":
    render()
