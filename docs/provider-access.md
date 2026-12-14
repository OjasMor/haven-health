# Getting patient records into Haven

## For a patient

You do not need a developer account. In **Add a record**, select the person whose records you’re adding.

- **Have a portal account?** Choose **Find my portal’s download guide**. Sign in with the provider, download a report or a supported export, then drop it into Haven. Check the patient name, dates and results. See the [portal instructions](importing.md).
- **Use an iPhone?** In Health, choose Summary → your picture → Health Records → Get Started or Add Account. Find the organization and tap Connect Account. [Apple’s instructions](https://support.apple.com/guide/iphone/iphc30019594/ios) explain how supported clinics update Health. Check for your results there. Export All Health Data and AirDrop the ZIP to your Mac, then add the ZIP in Haven. The ZIP may contain much more than lab results. Protect the copy in Downloads. Repeat to update Haven. The [iPhone companion](../companion/README.md) supports selected readings but requires a separate developer build.
- **See your provider’s sign-in button?** Use your provider’s website, check its domain, and compare the returned name and birth date with the selected Haven profile. If the details don’t match, cancel. Only after confirmation does Haven import supported, dated, final lab observations. You can check again or disconnect in **Add a record**. Disconnecting stops local access and keeps imported results. Revoke authorization at the portal as well if desired.

The public catalog starts empty. **No live organization has been verified in this release.** File import works independently of this pilot. A provider can return incomplete or outdated information. Check the original portal for corrections, withdrawals, missing results or urgent updates. Haven does not monitor emergencies.

## For the developer publishing Haven

Registration belongs to the app publisher. Start with a patient-facing, read-only deployment. Users then authorize their own accounts at participating organizations. Do not distribute a shared login, secret, private key or refresh token.

### 1. Register the test app

Sign in to [Epic on FHIR → Build Apps](https://fhir.epic.com/Developer/Apps) and create a new app. Use your actual publisher details and review terms yourself. Suggested values follow. Names can vary in the registration interface.

| Field | Value |
| --- | --- |
| Name | Haven |
| Description | A Mac app that lets patients review lab results over time, open their sources and prepare questions for visits. |
| Audience and launch | Patients, standalone native application, SMART on FHIR R4 |
| Authorization | Public client, code flow with PKCE S256, no embedded client secret |
| Patient APIs | Patient.Read (R4) and Observation.Search (Labs) (R4) |
| Test redirect URI | `http://127.0.0.1:48763/callback/epic-test` |
| Persistent access | Off for this public-client Epic test |
| Distribution | Check eligibility for Enable Auto-download with the applicable USCDI version |
| Status | Save for sandbox use. Leave Ready for Production unchecked. |

Epic assigns separate IDs. Use only the **non-production public client ID** with the test endpoints. Confirm Epic accepts the exact native loopback redirect. If registration rejects it, the callback needs a supported alternative before sign-in can work.

### 2. Test without patient data

Use an isolated development installation and fictional profiles. For a local override, make a file named `providers.json` at the top of the test vault folder shown in Settings. Put the following array in the file with the non-production public ID substituted. Restart the native Mac app. A local override replaces the packaged catalog. An empty array disables connections.

```json
[
  {
    "id": "epic-test",
    "name": "Epic test patients",
    "client_id": "REPLACE_WITH_NONPRODUCTION_ID",
    "fhir": "https://fhir.epic.com/interconnect-fhir-oauth/api/FHIR/R4",
    "authorize": "https://fhir.epic.com/interconnect-fhir-oauth/oauth2/authorize",
    "token": "https://fhir.epic.com/interconnect-fhir-oauth/oauth2/token",
    "smart_version": 1,
    "offline": false
  }
]
```

Use a test patient from Epic’s sandbox. Verify the matching patient, signed-in browser callback, consent refusal, lab dates and units against the test chart, repeat imports, lock, disconnect and backup restore. Run `make test-review` for the offline browser suite and `cd server && uv run --all-extras pytest -q tests/test_portal.py` for protocol checks. These local tests simulate the provider. They cannot certify interoperability.

### 3. Activate real patient access

1. Verify the published privacy policy, support contact, organization details, release security and requested API scope. Complete the provider’s testing requirements. Review the [Epic patient-facing app rules](https://fhir.epic.com/Documentation?docId=patientfacingfhirapps) before accepting terms. Marking Ready for Production freezes most technical settings.
2. Check eligibility for automatic **client ID distribution**. Eligible read-only patient apps can reach participating organizations through that program. Other sites may require individual enablement. This step distributes permission for the app to connect. It does not transfer anyone’s records.
3. Start with one participating organization. Verify its [production endpoint](https://open.epic.com/MyApps/Endpoints) and SMART metadata against the provider. Register a distinct callback path for each configured server using its stable ID, for example `http://127.0.0.1:48763/callback/clinic-one`. Use the production public client ID and the verified HTTPS endpoints. Never repoint a sandbox entry at patient data.
4. Publish only validated registrations in [the bundled catalog](../server/haven/providers.json). Patients need no JSON, client ID or developer account. Test a consented pilot and compare against the original chart before advertising availability.
5. **Ongoing MyChart access requires more work.** Epic’s automatic distribution criteria for refresh-enabled clients require a vendor credential per organization. This implementation supports a public client only. Do not enable offline mode for Epic on the assumption that a public ID is sufficient. Evaluate a provider-approved credential architecture and its privacy implications separately. Never put a confidential credential in the Mac bundle.

### How background checks work

For providers that support public-client refresh, set `offline` to true only after verifying support. The patient must opt in before sign-in and the server must issue a refresh token. Haven then checks every six hours while the Mac app is running, the profile is unlocked and consent is current. Missed checks resume when eligible. Closing Haven stops the worker. There is no always-on service or mobile background agent.

The app uses [SMART standalone launch](https://hl7.org/fhir/smart-app-launch/app-launch.html), a system browser and a short-lived [native loopback callback](https://www.rfc-editor.org/rfc/rfc8252.html). Version 1 uses read scopes, version 2 uses read and search scopes. An authorization grants access to Patient and Observation data. Haven queries the laboratory category. The import is additive and reuses the FHIR mapper. It skips non-final entries, never removes a prior value automatically, and declines a check that exceeds 40 pages or 4,000 observations. A prior copy can remain after a correction. See [security and limits](security.md).
