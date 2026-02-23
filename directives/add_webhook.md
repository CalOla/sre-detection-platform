# Directive: Add a Webhook

## Goal
Register a new Modal webhook that listens for an event and executes a scoped directive.

## Inputs
- **slug**: URL-safe identifier for the webhook (e.g. `new-lead`, `daily-report`)
- **directive**: Path to the directive file this webhook will execute (e.g. `directives/process_lead.md`)
- **description**: One-line summary of what this webhook does

## Steps

1. **Create the directive file** for the webhook's task (if it doesn't exist).
   - Follow standard directive format: Goal, Inputs, Tools, Steps, Outputs, Edge Cases.
   - Save to `directives/<slug>.md`.

2. **Register the webhook** in `execution/webhooks.json`:
   ```json
   {
     "webhooks": {
       "<slug>": {
         "directive": "directives/<slug>.md",
         "description": "<description>",
         "tools": ["send_email", "read_sheet", "update_sheet"]
       }
     }
   }
   ```
   Only include the tools the webhook actually needs.

3. **Deploy to Modal**:
   ```bash
   modal deploy execution/modal_webhook.py
   ```

4. **Test the endpoint**:
   ```bash
   curl -X POST "https://nick-90891--claude-orchestrator-directive.modal.run?slug=<slug>" \
     -H "Content-Type: application/json" \
     -d '{"test": true}'
   ```

5. **Verify in Slack** — all webhook activity streams there in real-time.

## Available Tools for Webhooks
- `send_email` — send an email via the configured sender
- `read_sheet` — read rows from a Google Sheet
- `update_sheet` — write/append rows to a Google Sheet

## Endpoints
- List webhooks: `https://nick-90891--claude-orchestrator-list-webhooks.modal.run`
- Execute directive: `https://nick-90891--claude-orchestrator-directive.modal.run?slug={slug}`
- Test email: `https://nick-90891--claude-orchestrator-test-email.modal.run`

## Edge Cases
- **Slug collision**: Check `webhooks.json` before adding; update the existing entry if slug already exists.
- **Missing tools**: If a webhook needs a tool not in the available list, check with the user before proceeding.
- **Deploy failure**: Re-run `modal deploy` after fixing any syntax errors; do not skip the test step.

## Outputs
- Registered webhook accessible at `https://nick-90891--claude-orchestrator-directive.modal.run?slug=<slug>`
- Updated `execution/webhooks.json`
- Deployed Modal app
