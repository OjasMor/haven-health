# Getting patient records into Haven

## For a patient

You do not need a developer account. In **Add a record**, select the person whose records you’re adding.

- **Have a portal account?** Choose **Find my portal’s download guide**. Sign in with the provider, download a report or a supported export, then drop it into Haven. Check the patient name, dates and results. See the [portal instructions](importing.md).
- **Use an iPhone?** In Health, choose Summary → your picture → Health Records → Get Started or Add Account. Find the organization and tap Connect Account. [Apple’s instructions](https://support.apple.com/guide/iphone/iphc30019594/ios) explain how supported clinics update Health. Check for your results there. Export All Health Data and AirDrop the ZIP to your Mac, then add the ZIP in Haven. The ZIP may contain much more than lab results. Protect the copy in Downloads. Repeat to update Haven. The [iPhone companion](../companion/README.md) supports selected readings but requires a separate developer build.
- **See your provider’s sign-in button?** Use your provider’s website, check its domain, and compare the returned name and birth date with the selected Haven profile. If the details don’t match, cancel. Only after confirmation does Haven import supported, dated, final lab observations. You can check again or disconnect in **Add a record**. Disconnecting stops local access and keeps imported results. Revoke authorization at the portal as well if desired.

Haven has passed a sign-in and repeat import test against Epic’s sandbox using a fictional patient. **The public catalog is empty. No live health system has been verified in this release.** File import works independently of this pilot. A provider can return incomplete or outdated information. Check the original portal for corrections, withdrawals, missing results or urgent updates. Haven does not monitor emergencies.

Before connecting, read [Haven’s terms and privacy notice](https://haven-health-connect.vercel.app/terms). It explains [how to stop updates or delete your copy](https://haven-health-connect.vercel.app/terms#controls) and [how to contact support](https://haven-health-connect.vercel.app/terms#support). Keep health information and sign-in links out of email.

## For the developer publishing Haven

Registration belongs to the app publisher. Start with a patient-facing, read-only deployment. Users then authorize their own accounts at participating organizations. Do not distribute a shared login, secret, private key or refresh token.

### 1. Register the test app

Sign in to [Epic on FHIR → Build Apps](https://fhir.epic.com/Developer/Apps) and create a new app. Use your actual publisher details and review terms yourself. Suggested values follow. Names can vary in the registration interface.

| Field | Value |
| --- | --- |
| Name | Haven |
| Description | A Mac app that lets patients review lab results over time, open their sources and prepare questions for visits. |
| Audience and launch | Patients, standalone native application, SMART on FHIR R4 |
| Authorization | Public registrant, SMART v1 scopes, code flow with PKCE S256, no embedded client secret |
| Patient APIs | Patient.Read (Demographics) (R4) and Observation.Search (Labs) (R4) |
| Test redirect URI | `https://haven-health-connect.vercel.app/callback/epic-test` for the signed Haven build. Other publishers must use their own associated host. |
| Persistent access | Can Register Dynamic Clients, JWT Bearer Grant Type |
| Automatic Client Distribution | USCDI v3 where eligible |
| Status | Save, review the draft, then Save & Ready for Sandbox. Leave production unchecked. |

Epic assigns separate IDs. Use only the **non-production public client ID** with the test endpoints. [Epic’s app setup guide](https://fhir.epic.com/Documentation?docId=appfhirversion) allows up to an hour for changes to appear in the sandbox. Check the R4 metadata with the non-production ID in the Epic-Client-ID header. Confirm the authorize, token and register URLs before connecting. A public metadata response by itself does not prove the app is enabled.

### 2. Test without patient data

Use an isolated development installation and fictional profiles. For a local override, make a file named `providers.json` at the top of the test vault folder shown in Settings. Put the following array in the file with the non-production public ID substituted. Restart the native Mac app. A local override replaces the packaged catalog. An empty array disables connections.

```json
[
  {
    "id": "epic-test",
    "name": "Epic sandbox · Test patients",
    "callback_host": "haven-health-connect.vercel.app",
    "client_id": "REPLACE_WITH_NONPRODUCTION_ID",
    "fhir": "https://fhir.epic.com/interconnect-fhir-oauth/api/FHIR/R4",
    "authorize": "https://fhir.epic.com/interconnect-fhir-oauth/oauth2/authorize",
    "token": "https://fhir.epic.com/interconnect-fhir-oauth/oauth2/token",
    "epic_registration": "https://fhir.epic.com/interconnect-fhir-oauth/oauth2/register",
    "smart_version": 1,
    "offline": true
  }
]
```

Use a [fictional test patient from Epic’s sandbox](https://fhir.epic.com/Documentation?docId=testpatients). In Epic’s consent screen, “Other Data” can cover dynamic client registration. Check the individual resources before approving. For this configuration the expected three are registration, R4 Patient.Read (Demographics) and R4 Observation.Search (Labs).

Haven’s registration has only HTTPS returns. A developer testing an unsigned build with a separate sandbox registration can omit `callback_host` and register `http://127.0.0.1:48763/callback/epic-test` for that test only.

The sandbox check exercised Epic’s authorization code exchange, per-device registration, patient matching and a lab search. Both a numeric and a text result imported. A forced repeat using a fresh JWT added no duplicates. The search also returned a processing warning. Haven shows provider warnings separately from the number of skipped observations and stops the import on errors. This test used a disposable vault and no production registration.

Verify the matching patient, signed-in browser callback, consent refusal, lab dates and units against the test chart, repeat imports, lock, disconnect and backup restore. Run `make test-review` for the offline browser suite and `cd server && uv run --all-extras pytest -q tests/test_portal.py tests/test_portal_https.py` for protocol checks. These local tests simulate the provider. They cannot certify interoperability.

### 3. Verify the HTTPS return on Mac

The signed Mac build also passed an end-to-end sandbox test with Apple's [HTTPS callback](https://developer.apple.com/documentation/authenticationservices/aswebauthenticationsession/callback/https%28host%3Apath%3A%29). The system browser returned directly to Haven. After confirming the fictional patient, Haven imported two final results. The background worker and a manual check each obtained fresh access and added zero duplicates. Epic returned a warning on all three searches. The test shortened only the first scheduled delay in a disposable vault, then disconnected and removed the vault. It did not test a six-hour wait or live patient access.

To repeat on macOS 14.4 or later, use these steps.

1. Check that the exact HTTPS return for the test object is registered. Haven verified both `/callback/epic-test` and `/callback/portal-01` against the sandbox. The latter used the notarized Developer ID build. The path alone never selects a real provider.
2. Publish just [the static callback site](../deploy/epic-return/) to the dedicated host. Check that [the origin](https://haven-health-connect.vercel.app/.well-known/apple-app-site-association) and [Apple’s CDN](https://app-site-association.cdn-apple.com/a/v1/haven-health-connect.vercel.app) both return JSON with the signed app’s full identifier in `webcredentials.apps`. For a different publisher, replace the host, entitlement, association and Epic URIs together.
3. Follow the [signed Mac build instructions](../macos/README.md#signed-provider-development-build). Use the test object above in a disposable vault. Reconnect after changing a registered address. A local build without the entitlement offers file import instead.
4. Compare the imported results with the fictional patient’s chart. Leave the profile unlocked through a scheduled check. The open connection card reads local status when the window regains focus and every 30 seconds while visible. These reads do not trigger provider requests.
5. Check that cancellation, locking and an expired sign-in all require starting over. Verify that no code is passed through the web interface. On an unsupported browser the static page should tell the patient to close it. Never ask them to copy a callback URL.

### 4. Activate real patient access

Haven’s sandbox registration uses [`/terms`](https://haven-health-connect.vercel.app/terms) for **Terms and Conditions Secure URL** and [`/privacy`](https://haven-health-connect.vercel.app/privacy) for **Additional Disclosure Information URL**. Both paths serve [one notice](../deploy/epic-return/terms.html). Epic rejected a URL containing `#privacy`. If you publish a fork, use your own notice, support contact and HTTPS addresses.

1. Verify the published privacy policy, support contact, organization details, release security and requested API scope. Review the data use questionnaires with the publisher. Complete the provider’s testing requirements. Review the [Epic patient-facing app rules](https://fhir.epic.com/Documentation?docId=patientfacingfhirapps) before accepting terms. Marking Ready for Production freezes most technical settings.
2. Check eligibility for automatic **client ID distribution**. Eligible read-only patient apps can reach participating organizations through that program. Other sites may require individual enablement. This step distributes permission for the app to connect. It does not transfer anyone’s records.
3. Choose the permanent host and register a distinct exact HTTPS return for each validated provider before finalizing the registration. Haven constructs `https://<callback_host>/callback/<provider-id>`. Use a stable catalog ID separate from `epic-test`. Review hosting access logs, query retention and privacy obligations before using live accounts. Remove any unneeded test redirects. Verify a signed, notarized distribution build on another Mac. See [Epic’s native app guidance](https://fhir.epic.com/Documentation?docId=oauth2).
4. Start with one participating organization. Verify its [production endpoint](https://open.epic.com/MyApps/Endpoints) and SMART metadata against the provider. If the SMART metadata advertises a distinct HTTPS `issuer`, set `issuer` to that exact value for [authorization response checks](https://www.rfc-editor.org/rfc/rfc9207.html). Keep the FHIR URL as the audience. Check the site’s metadata with the registered app ID to verify the dynamic registration URL. Confirm dynamic registration and patient authorization work at that site. Use the production public client ID and verified HTTPS endpoints. Never repoint a sandbox entry at patient data.
5. Publish only validated registrations in [the bundled catalog](../server/haven/providers.json). Patients need no JSON, client ID or developer account. Test a consented pilot and compare against the original chart before advertising availability.

### How background checks work

For [Epic native offline access](https://fhir.epic.com/Documentation?docId=Oauth2&section=Standalone-Oauth2-OfflineAccess-0), set both `offline` and `epic_registration` as shown above. The patient opts in before sign-in. Haven uses the first token once to register a public key, then signs a fresh JWT bearer grant for each access token. The device key is specific to one profile and portal. Haven saves it to the encrypted vault only after the patient confirms their identity. Authorization lasts only as long as the portal allows. Cancellation discards the local key. To revoke the provider-side grant, use the portal.

For other providers that support public-client refresh, omit `epic_registration` and set `offline` to true only after verifying support. Automatic checks require opt-in and an issued refresh token. For one-time public-client imports, omit both fields.

Haven checks every six hours while the Mac app is running, the profile is unlocked and consent is current. Missed checks resume when eligible. Closing Haven stops the worker. There is no always-on service or mobile background agent.

The app uses [SMART standalone launch](https://hl7.org/fhir/smart-app-launch/app-launch.html), a system sign-in session for associated HTTPS domains, or a browser with a short-lived [loopback callback](https://www.rfc-editor.org/rfc/rfc8252.html) for local testing. Version 1 uses read scopes, version 2 uses read and search scopes. An authorization grants access to Patient and Observation data. Haven queries the laboratory category. The import is additive and reuses the FHIR mapper. It skips non-final entries, never removes a prior value automatically, and declines a check that exceeds 40 pages or 4,000 observations. A prior copy can remain after a correction. See [security and limits](security.md).

## When sign-in fails before the member sees a login form

Confirm both SMART discovery and R4 metadata with the production `Epic-Client-ID` header.
A generic response may point to a different issuer. Follow [Epic’s discovery instructions](https://fhir.epic.com/Documentation?docId=oauth2)
and the [published regional endpoint](https://open.epic.com/MyApps/Endpoints).
An enabled key or a registration endpoint alone does not verify patient access.

The private Northern California pilot checks for a server error only when the person
asks to sign in. It uses a disposable PKCE challenge and follows at most one specific
Kaiser HTTPS handoff, including its explicit default port. It sends no browser
cookies, reads no response body and never redeems this check. A server error
leaves the patient connection unopened. Retry runs the check again. The direct
browser option starts normal signed authentication with fresh state and PKCE.
Only a successful patient match and import establish a working connection.

For a one-time copy, use [Kaiser’s health summary](https://healthy.kaiserpermanente.org/secure/medical-record/health-summary).
Follow [Kaiser’s download instructions](https://healthy.kaiserpermanente.org/northern-california/support/help/medical-record/download-health-record)
and choose the original ZIP in Haven. Verify the profile and review imported results.
A summary may leave out historical results and does not enable ongoing sync.
