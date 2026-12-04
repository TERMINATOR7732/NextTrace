# SLA Calculation Rules (M08)

## Clock Semantics

1. **First-Response Clock:**
   - Satisfied **only** by a qualifying public customer reply (`TicketMessageVisibility.CUSTOMER_REPLY`) authored by an active internal support user.
   - Internal notes (`INTERNAL_NOTE`) and customer messages do **not** satisfy first response.
2. **Resolution Clock:**
   - Satisfied when a ticket transitions to a terminal resolved state (`resolved` or `closed`).
3. **Business Calendar & DST Handling:**
   - All timestamps are persisted in UTC.
   - Business-hour calculations convert UTC instants to the calendar's `ZoneInfo` IANA timezone, walk working intervals (supporting multiple intervals per day, holidays, and exceptional working days), and convert back to UTC so DST transitions are handled by `zoneinfo` without manual offset math.
4. **Pause / Resume (`waiting_on_customer`):**
   - When `pause_on_waiting_on_customer` is enabled, entering `waiting_on_customer` sets `is_paused=true` and `paused_at`.
   - Leaving `waiting_on_customer` computes elapsed pause time (business seconds if business-hours mode, wall-clock seconds otherwise), increments `accumulated_paused_seconds`, and shifts un-met deadlines forward without double counting.
5. **Priority & Policy Recalculation:**
   - Changing priority re-evaluates the matching active SLA policy and recalculates un-met deadlines from `ticket.created_at` + `accumulated_paused_seconds`, while preserving `first_response_met_at` and historical `TicketSlaEvent` entries.
