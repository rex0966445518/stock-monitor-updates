# 空雷大師 Pro

Independent source snapshot 81b97800fb1fb13633a1787b84e41585bed1b040; original project untouched. Permanent ID tw.leiyunze.wick.pro; debug preview ID tw.leiyunze.wick.pro.preview. Existing app tw.leiyunze.wick stays installed with its original private storage. Membership backend is shared; local watchlists, encrypted API credentials and history do not automatically migrate. Avoid concurrent monitoring with one free API key.

Preview is not the permanent upgrade path; its updater intentionally refuses. Permanent updater reads only dedicated tag wick-radar-pro-stable, assets WickRadarPro.apk and wick-radar-pro-update.json, enforcing package, higher version, SHA-256, bytes, identical installed signer. Never uninstall or clear original app.

Securely provision a persistent release keystore and offline backup, then five dedicated Actions secrets WICK_PRO_KEYSTORE_B64, WICK_PRO_STORE_PASSWORD, WICK_PRO_KEY_ALIAS, WICK_PRO_KEY_PASSWORD, WICK_PRO_CERT_SHA256. Never commit the key or generate an ephemeral production signer. Use wick-radar-pro.yml workflow_dispatch sign_candidate=true only after configuration; it requires data and coexistence gates and produces a candidate, not a release. Physical acceptance of the exact signed candidate including authorized live quotes, background/voice and data retention is still required. Use separate manual promotion workflow only after acceptance. No debug APK may be promoted. Subsequent releases increment versionCode and use the same persistent signer.

Initial code 1, version 1.0.0. Copied legacy instrumentation tests require adaptation for Pro-specific cross-version fixtures; not a claim of physical acceptance.
