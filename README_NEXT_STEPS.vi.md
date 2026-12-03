# Bàn giao giả lập trận chiến S19 — 03/12/2026

## Bắt đầu ở đây

Repo đang sửa là **TFT-Copilot**, trên máy hiện tại ở `C:\UnityProject\TFT-Copilot`. Không phải dự án Unity Perfect Cleaning. Nhánh: `codex/vietnamese-language`. Remote của người dùng là `fork` → `https://github.com/tranduc0102/TFT-Copilot.git`; `origin` là repo tác giả gốc, không có quyền push.

Đọc file này, `simulation/README.md`, `simulation/mechanics-evidence.json` và kiểm tra `git status` trước khi tiếp tục. Không cần clone lại nếu checkout này còn tồn tại.

## Phần đã chạy được

- Mục **Giả lập trận chiến** trên web `/battle` và overlay `Start-Overlay.cmd`.
- Hai bàn tùy chỉnh tướng, sao, đồ, vị trí; bàn mẫu; sao chép từ bàn chính; chạy nhiều seed/lượt; xuất JSON.
- Engine Python S19 độc lập, không cần engine mùa cũ, không gọi Codex/LLM, không tự chụp màn hình. Chạy trên CPU.
- **Chỉ đánh thường:** nhận chỉ số của 94 tướng, tắt toàn bộ kỹ năng/nội tại. Hỗ trợ 1–3 sao theo hệ số mô hình, chưa xác minh hệ số S19 bằng trận thật.
- **Kỹ năng thử nghiệm:** Elise, Kennen, Lillia, Neeko, Taric, Ziggs, Karthus. Có hồi máu, lá chắn, làm choáng, biến hình, sát thương lan và tái kích hoạt đơn giản theo từng handler.
- 25 đồ có rule: 10 mảnh và 15 đồ ghép. Đồ khác bị từ chối, không âm thầm bỏ hiệu ứng.
- Hex 8×7, BFS tránh ô bị chiếm, tầm đánh, giáp/kháng phép, chí mạng, mana và xử lý ý định đánh cùng tick để có thể hòa khi hai bên cùng chết.
- Replay lượt đầu có **ảnh tướng, ảnh đồ, sao, thanh máu, vùng kỹ năng và đường đòn có mục tiêu**. 94 ảnh tướng + 140 ảnh đồ đã lưu vào repo, tổng khoảng 4,3 MB; runtime lấy ảnh local. Ảnh chỉ được decode khi cần, không nạp cả roster vào canvas.
- Elise xét kẻ địch đầu tiên chắn đường trên ray hex. Đây là ray rời rạc, chưa phải hitbox projectile liên tục của client.
- Web giới hạn 200 lượt, một bài chạy đồng thời, 15 giây wall time; native tối đa 1000 lượt, chạy worker và có nút dừng.
- Tỷ lệ mang nhãn **của mô hình**. Có thắng/thua/hòa/chưa phân định và khoảng lấy mẫu Wilson 95%. `live_win_probability = null`, `live_calibrated = false`.

## Chưa xong — không được ghi là đã mô phỏng đầy đủ mùa 19

1. **87 kỹ năng còn lại chưa có handler.** Bảy handler hiện có cũng chưa hoàn chỉnh. Khi thêm tướng phải mô tả rõ chọn mục tiêu, vùng tác động, cast/release timing, mana lock, projectile, nội tại, biến hình, triệu hồi và cơ chế đặc biệt. Không lấy đánh thường thay cho kỹ năng rồi gọi là hỗ trợ đầy đủ.
2. **49 tộc/hệ và 357 lõi chưa áp dụng trong giao tranh.** Chưa có tùy chọn nhập lõi, mốc tộc/hệ, trạng thái mở khóa hoặc nâng cấp riêng của từng trận. Chức năng tra cứu và đếm tộc/hệ trước đây vẫn hoạt động riêng.
3. **115 đồ còn lại chưa mô phỏng**, dù ảnh đã có. 25 đồ đang có cũng cần kiểm tra thứ tự proc, stacking, khóa thời gian và tương tác với kỹ năng. Không đánh đồng có icon/chỉ số với có đủ effect handler.
4. **Chưa kiểm chứng bằng log trận thật.** 1.000 lượt mô phỏng không phải 1.000 trận thật. Không công bố độ chính xác hoặc xác suất thắng ingame từ báo cáo này.
5. Mana khi chịu sát thương, ưu tiên mục tiêu theo vai trò, attack windup, di chuyển, timing đạn, giáp/kháng phép âm, crit và tăng chỉ số theo sao cần đối chiếu lại với S19. Các con số hiện nằm trong `set19.json → assumptions`.
6. Chưa có overtime, hitbox liên tục, projectile bay qua nhiều tick, né/đổi mục tiêu, untargetable, summon, hồi sinh, trạng thái từ vòng trước và hệ thống nâng cấp thay đổi kỹ năng.
7. Chưa tự lấy bàn đấu từ client/trận đang chơi. Overwolf cần whitelist; người dùng chưa có. Không bật lại screenshot/AI cloud tự động, không yêu cầu API để chạy giả lập.
8. UI đã thử với bàn mẫu và màn hình nhỏ; cần thêm kiểm thử thủ công khi native overlay chạy cạnh game thật. Chưa xác nhận % thắng hoặc positioning sát client.

## Video đã tham khảo và việc cần đo tiếp

Nguồn chính: [video kỹ năng 94 tướng của Đấu Trường Chân Lý / TFT Cafe](https://www.youtube.com/watch?v=jxLF5EojAwY). Đã đọc phụ đề tự động và xem một số khung hình, không đo frame timing đầy đủ. [PBE Rundown chính thức](https://www.youtube.com/watch?v=r3oCjVF9nIc) mới kiểm tra nguồn/mở đầu, chưa xem hết hơn hai giờ.

Mốc tham khảo: Elise 12:33–12:46; Ziggs 12:46–12:54; Kennen 13:41–13:47; Lillia 13:55–14:04; Neeko 14:06–14:16; Taric 14:41–14:46. Bản ghi chi tiết và thông số chưa xác nhận ở `simulation/mechanics-evidence.json`.

**Không có timing nào đã được đo đủ điều kiện từ video.** Video giới thiệu/PBE có thể khác bản live 19.1; cần xác nhận patch, FPS/tốc độ phát, đồ, lõi, sao, tộc/hệ và các tướng khác trước khi suy ra vùng/nhịp chiêu. Không dùng vòng VFX của tướng khác để đo AoE.

Ưu tiên tiếp theo:

1. Kiểm chứng bảy tướng đang có trước khi mở rộng. Xác định tâm AoE Lillia; thứ tự giảm sát thương Kennen; ba tia Neeko; bán kính/chọn đồng minh Taric; tốc độ và va chạm tơ Elise; đạn Ziggs; delay/retarget Karthus.
2. Thu thập nhiều tình huống bố trí khác nhau, ghi URL + timestamp + đầu vào + quan sát + mức tin cậy. Chỉ thay tham số khi đủ bằng chứng, kèm regression test; để trống số chưa biết.
3. Tách scheduler projectile/cast khỏi effect handler, thêm đường thẳng/hình nón/vùng tròn theo hex và phép thử trúng/trượt/rìa vùng. Sau đó thêm tướng từng nhóm có chung cơ chế.
4. Áp dụng tộc/hệ cơ bản và mở rộng đồ trước khi so sánh đội hình hoàn chỉnh. Thêm trạng thái lõi/nâng cấp khi engine đọc được chúng.
5. Lưu tập giao tranh kiểm chứng độc lập; so cả người thắng, thời điểm cast, sát thương, máu còn lại. Chỉ gọi là hiệu chuẩn sau khi có đánh giá trên tập chưa dùng để chỉnh engine.

## File cần sửa khi tiếp tục

| File | Vai trò |
|---|---|
| `simulation/season19.py` | Engine S19, stats, handler, ray, replay, tổng hợp kết quả |
| `simulation/set19.json` | Phiên bản mô hình, thông số 7 tướng/25 đồ, giả định và hash catalog |
| `simulation/mechanics-evidence.json` | Nguồn, mốc video, quan sát và phần chưa xác nhận |
| `simulation/coverage.py` | Phân biệt metadata, handler thử nghiệm và cơ chế đầy đủ |
| `backend/app.py` | API `/api/simulation/catalog`, `/api/simulation`, trang `/battle` |
| `frontend/battle.*` | UI web, chỉnh hai bàn và replay canvas |
| `overlay/battle.py` | UI Qt, worker, replay, xuất JSON |
| `overlay/window.py` | Tích hợp tab và board editor có ảnh |
| `simulation/portraits.py` | Manifest ảnh local dùng chung |
| `scripts/cache_portraits.py` | Tải lại ảnh gốc và ghi checksum/nguồn |
| `tests/test_season19_simulator.py` | Test cơ chế, asset, API, native worker/replay |
| `examples/simulator-set19.json` | Bàn mẫu tái lập được |

Catalog S19 nằm ở `data/packs/set19`. Engine kiểm tra SHA-256 file champions/items chuẩn hóa LF: nếu cập nhật catalog, phải rà rule và cập nhật hash có chủ đích, không bỏ kiểm tra để ép chạy. Giữ nguyên S18 và không đổi tên handler mùa cũ thành mùa mới.

## Chạy lại và kiểm tra

```powershell
cd C:\UnityProject\TFT-Copilot
.venv\Scripts\python.exe run.py
# Mở http://localhost:8000/battle
# Native: Start-Overlay.cmd

.venv\Scripts\python.exe scripts/simulate_set19.py --input examples/simulator-set19.json --output scratch/s19-result.json --trials 1000

$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONUTF8='1'
.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:TFT_SIMULATOR_SOURCE="$PWD/scratch/simulator-upstream"
node --test tests/*.test.cjs tests/*.test.mjs
```

Môi trường hiện tại đã cài dependencies trong `.venv`. Nếu cần cài lại bằng uv: `uv pip install --python .venv/Scripts/python.exe -r requirements.txt -r requirements-overlay.txt`. Engine S19 CLI chỉ dùng thư viện chuẩn Python; không cần Node/Qt để tính toán.

Lần kiểm tra gần nhất: **67 Python + 15 JavaScript pass**, không skip hai integration test legacy khi đặt source như trên; hai test upstream cũng pass sau bản vá. Browser đã xác nhận chạy mẫu, ảnh tướng/đồ local, replay, lỗi kỹ năng chưa hỗ trợ, không tràn ngang ở 328px; native được kiểm tra Qt offscreen. Không suy ra từ test đó rằng cơ chế S19 đã đúng game.

Bàn mẫu Taric/Ziggs gặp Lillia/Neeko, 2★, Warmog/Shojin, seed 1901: **350 thắng / 650 thua / 0 hòa / 0 chưa phân định trong 1.000 lượt**, khoảng 4,7 giây tính toán ở lần chạy ghi báo cáo. Kết quả chỉ của mô hình `s19-experimental-2`; xem `simulation/reports/set19-example.json`.

## Engine cũ đã tải, không dùng làm dự đoán S19

`teamfight-simulator` commit `a3faa9ec8f278a4a3245ffb17032178f2bc66dad` chỉ có handlers mùa 6/6.5. Checkout thử ban đầu ở `C:\UnityProject\teamfight-simulator`; setup tái lập đặt ở `scratch/simulator-upstream`. Cả hai không nằm trong commit của Copilot. `scripts/setup_simulator.py` tự tải, cài pnpm 8.15.9 theo lockfile và áp hai patch đã checksum trong `simulation/patches.json`.

Đã sửa Brand thiếu return effect gây spam chiêu và thêm hỗ trợ giữ delay khi khởi tạo. Adapter Node có seed, timeout, kiểm tra revision/patch/ID và xử lý promise giữa tick. Benchmark legacy cho thấy bài Ahri mirror còn lệch bên (437/563 trong 1000 lượt), nên không coi nó là chuẩn hiệu chuẩn. `scripts/benchmark_simulator.py` chỉ có sáu bài kiểm soát, chưa phải sweep toàn bộ roster.

## Khi commit/push tiếp

Kiểm tra staged files, asset mới, manifest, rule và các file phụ thuộc; chạy `git diff --cached --check`. Đọc lại dữ liệu từ commit thật, nhất là hash catalog và ảnh manifest. Push đúng remote `fork`/nhánh `codex/vietnamese-language`, rồi so SHA local với remote. Không stage `scratch`, `.venv`, log, credentials hoặc repo simulator đã tải.
