# School onboarding notifications

ExamPrep sends two transactional notifications to the principal's registered email address and mobile number:

- `application_received`: sent immediately after a school application is committed.
- `application_approved`: sent only after a platform administrator approves and activates the school.

## Email (Resend)

Configure these backend environment variables in the Vercel project `examprep`:

- `RESEND_API_KEY`: Resend API key.
- `NOTIFICATION_FROM_EMAIL`: sender identity on a domain verified in Resend, for example `ExamPrep Kenya <notifications@your-verified-domain>`.

## WhatsApp (Meta WhatsApp Cloud API)

Configure:

- `WHATSAPP_ACCESS_TOKEN`: permanent/system-user access token with WhatsApp messaging permission.
- `WHATSAPP_PHONE_NUMBER_ID`: the WhatsApp Business phone-number ID (not the visible phone number).
- `WHATSAPP_API_VERSION`: optional; defaults to `v22.0`.
- `WHATSAPP_APPLICATION_RECEIVED_TEMPLATE`: optional; defaults to `school_application_received`.
- `WHATSAPP_APPLICATION_APPROVED_TEMPLATE`: optional; defaults to `school_application_approved`.

Create and get Meta approval for two English WhatsApp message templates. Their BODY parameters must match these exact orders:

1. `school_application_received`: `{{1}}` principal name, `{{2}}` school name, `{{3}}` application reference.
2. `school_application_approved`: `{{1}}` principal name, `{{2}}` school name, `{{3}}` school code, `{{4}}` ExamPrep sign-in URL.

The principal's phone must be a Kenyan mobile number (07..., 01..., or +254...). The API normalizes it to international format.

## Shared setting

- `PUBLIC_APP_URL`: the ExamPrep web app URL included in the approval message.

## Delivery tracking and retries

Each channel and event has a delivery record. A successful channel is not sent twice if the other channel fails. Failed or unconfigured deliveries can be retried by a platform administrator:

`POST /api/admin/school-onboarding/applications/{school_id}/notifications/retry?event=application_received`

Use `event=application_approved` to retry the approval message. The approval retry is blocked unless the school is already approved. Notification provider failures do not undo a submitted application or an approval; the API response reports each channel's delivery status.

Never commit provider tokens to GitHub or expose them in frontend environment variables. Add them as encrypted backend environment variables in Vercel.
