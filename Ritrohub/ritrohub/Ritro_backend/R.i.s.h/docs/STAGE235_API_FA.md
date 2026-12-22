# Stage235 API Notes

تمام مسیرها زیر `/api` هستند. مسیرهای کاربری به نشست `ritro_session` نیاز دارند. مسیرهای `/api/admin/distribution/*` فقط Owner هستند.

## Website / Client

### Create job
`POST /api/distribution/jobs`

```json
{"release_id": 123, "client_handoff": true}
```

`client_handoff=true` فقط `job_id` را به وب می‌دهد. Electron باید با همان حساب به endpoint claim درخواست بفرستد.

### Claim job
`POST /api/distribution/jobs/{job_id}/claim`

پاسخ شامل `download_url` کوتاه‌مدت است. این URL را فقط در main process Electron نگه دارید؛ در renderer، localStorage، log یا لینک عمومی قرار ندهید.

### Update job
`PATCH /api/distribution/jobs/{job_id}`

```json
{"status":"downloading","bytes_transferred":1048576,"last_error":""}
```

وضعیت‌های terminal: `completed`, `failed`, `cancelled`, `expired`.

## Catalog / Owner

- `GET /api/distribution/catalog?limit=40&offset=0&q=...`
- `GET /api/distribution/catalog/{slug}`
- `GET /api/distribution/catalog/{slug}/select-release?target_version=...&preferred_source=...`
- `GET /api/distribution/sources/{source_id}/search?q=...` برای Steam Store و matchهای تأییدشدهٔ P30Day؛ خروجی P30Day فقط reference است.
- `POST /api/admin/distribution/import-steam-catalog?offset=0&limit=250`
- `POST /api/admin/distribution/games`
- `PATCH /api/admin/distribution/games/{game_id}`
- `POST /api/admin/distribution/games/{game_id}/projects/{project_id}/link`
- `POST /api/admin/distribution/releases`
- `PATCH /api/admin/distribution/sources/{source_id}`
- `POST /api/admin/distribution/sources/{source_id}/check`

Import Steam فقط متادیتای Steam Store را وارد می‌کند؛ لینک دانلود شخص ثالث را import نمی‌کند.

## Activation records

- `POST /api/distribution/activations`
- `GET /api/distribution/activations`
- `PATCH /api/distribution/activations/{activation_id}`


`POST /api/distribution/activations` با `project_id`, `release_id`, `installation_type`, `status`, `backup_manifest`, `client_install_id`.

`backup_manifest` فقط metadata محدود شامل schema، تعداد فایل‌ها، تعداد backupها، hash manifest و version را می‌پذیرد؛ مسیرهای محلی یا نام‌های دلخواه ارسال نکنید.
