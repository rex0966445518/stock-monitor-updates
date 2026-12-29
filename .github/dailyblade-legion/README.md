# 每天教我一點點・軍團版更新

使用者在軍團版開啟「設定 → 一鍵更新」，依 Android 畫面確認安裝。保留已安裝的軍團版與應用程式資料。

## 發布程序

1. 以 main 的 dailyblade-legion/latest.json 為目前版本。提高 versionCode 及三段版本名稱。保留 tw.rex.dailyblade.legion、軍團版簽章、WebView 網址、存檔與提醒設定。勿修改另一套 dailyblade 的檔案。
2. 在受保護的建置環境完成測試、簽署和核對。GitHub 只接收已簽署的安裝檔差異資料，請不要提交金鑰庫、密碼、個人存檔或原始碼壓縮包。
3. 在最新 main 的工作副本，將 BUILD_TOOLS 指向 Android SDK Build Tools 35.0.0，執行 python3 .github/dailyblade-legion/release.py pack /path/to/signed.apk。只把產生的 dailyblade-legion-candidate/ 送到程式列出的新分支 dailyblade-legion-publish-vX.Y.Z。不要把這個分支合併到 main。
4. 擁有者推送發布分支後，GitHub Actions 會核對線上版本、套件識別碼、已知簽章、檔案大小、SHA-256、更新網址與本機儲存位置。它也會以兩個 APK 內的遊戲進行模擬升級，測試一般續玩、備份恢復、新進度優先和轉盤防重領。
5. 檢查通過後，另一個工作重建相同的已簽署檔案，只將新 APK 和 latest.json 一次寫入 main。若 main 已變動，從最新 main 重新核對。禁止強制覆寫。
6. 確認工作狀態並以公開的 main 網址重新下載，核對安裝檔與清單。若寫入成功但下載核對失敗，先檢查 main 的提交及快取，不要重複發布。手動啟動 main 上的工作只檢查現有版本。

相容測試使用模擬的 Android 介面和測試帳本，不讀取玩家裝置。若需要變更存檔格式，先實作向前相容的遷移機制並更新測試。
