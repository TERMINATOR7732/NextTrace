# Incident Management

NextTrace distinguishes operational **Incidents** from individual customer **Tickets** and underlying **Problems**.

## Core Concepts

- **Incident (`INC-YYYYMMDD-XXXXXX`)**: An operational event (`SEV1`–`SEV4`) affecting one or more services or customer organizations.
- **Explicit Organization Association**: Affected organizations are linked explicitly via `incident_organizations` (`support.incidents.manage`) or automatically when an authorized ticket is linked.
- **Shared Multi-Organization Disclosure Boundary**:
  - Internal engineers with `support.incidents.read` only see organizations, linked tickets, evidence, and customer updates for organizations in their active `OrganizationSupportGrant` scope.
  - Customer users query `/api/v1/organizations/{organization_id}/incidents` and receive only `IncidentCustomerUpdate` records published specifically to their verified `organization_id`.
  - Customer endpoints never expose `is_shared`, other organization IDs/names, internal notes, or linked tickets.
- **Customer Update Confirmation Gate**: Publishing a customer-facing update requires `support.incidents.publish` and explicit `confirm_customer_visible=true`.
- **SLA Independence**: Resolving an incident never auto-resolves linked tickets and never resets or alters ticket SLA deadlines.
