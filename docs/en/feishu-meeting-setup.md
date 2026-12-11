# Enable Feishu meeting reservations

Bookings and pasted participant links work without a provider. Enable automatic Feishu scheduling only for the organizations that request it.

1. Register a Feishu application approved for the target tenant. For a multi-customer service, use a distribution method approved for those tenants. Enable user authorization with `calendar:calendar` and `offline_access`. Verify the app may read the current user profile, obtain the primary calendar, manage events, and add attendees.
2. Register the exact HTTPS redirect on the public **web** origin, ending in `/feishu-meeting-callback.html`. The callback and booking tab must have the same origin. Exclude callback query strings from proxy and analytics logs.
3. Configure the API host using `FEISHU_MEETING_APP_ID`, `FEISHU_MEETING_APP_SECRET`, `FEISHU_MEETING_REDIRECT_URI`, and `FEISHU_MEETING_ORGANIZATIONS` (comma-separated organization UIDs; an empty value disables the feature). Use the deployment's protected, non-example 32-byte hex `AES_KEY` and retain encrypted backups. Keep credentials out of the web build, Git and screenshots. The API needs outbound HTTPS to accounts.feishu.cn and open.feishu.cn.
4. Apply migrations 0111 and 0112 to an independently recoverable database, restart the API, and sign in as a test organizer. Connect at booking time. Verify the calendar has one event after a retry, check the participant link, explicitly send a selected attendee an invitation, move the time and cancel it. Verify a minutes-only reader cannot see the link. Local simulated-provider tests do not certify the app or tenant's live permissions.

External edits are checked on demand. Platform does not subscribe to the user's entire calendar or import existing events. No weekly recurring series, automatic recording, Tencent Meetings OAuth or Zoom OAuth is included.

See [Feishu calendar events](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/create) and [user authorization](https://open.feishu.cn/document/authentication-management/access-token/obtain-oauth-code).

For an isolated browser acceptance run, use `E2E_FEISHU_FIXTURE=1 E2E_DEPLOYMENT_MODE=single_organization pnpm e2e tests/e2e/specs/meeting-booking.spec.ts`. The fixture uses synthetic users and never calls Feishu.
