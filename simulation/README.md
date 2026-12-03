# Mô phỏng cục bộ, không gọi LLM

## Giả lập trận chiến mùa 19

Mở tool web như bình thường, chọn **Giả lập trận chiến**, hoặc truy cập `http://localhost:8000/battle`. Với overlay, chạy `Start-Overlay.cmd` và mở tab cùng tên. Chọn **Bàn mẫu S19** để thử ngay, hoặc nhập hai đội, số sao, đồ và vị trí. Web có nút lấy bàn từ trang chính; overlay có nút lấy từ **So hai bàn**. Mô phỏng không gọi Codex, không tiêu token LLM, không chụp màn hình. Không cần cài repo nguồn cũ để dùng mô hình S19.

Hai chế độ được ghi riêng:

- **Chỉ đánh thường:** dùng chỉ số cơ bản từ catalog cho 94 tướng; tắt toàn bộ kỹ năng/nội tại. Đây là bài thử chỉ số, không thể hiện đầy đủ sức mạnh tướng.
- **Kỹ năng & nội tại thử nghiệm (94/94 tướng — đủ 33/33 tướng có nội tại):** toàn bộ tướng 1, 2, 3, 4, 5 và 7 vàng mùa 19 đều có handler tách gọn trong `simulation/skills19/` (`tier12.py`, `tier3.py`, `tier4.py`, `tier57.py`). Giá trị kỹ năng đọc từ tooltip S19 (riêng 4 tướng catalog ghi `hp=0` là Tibbers, Shyvana, Locke, Sona có `base_hp_override` tường minh trong `set19.json`); xử lý sát thương phép/vật lý/chuẩn, hồi máu, lá chắn, máu tối đa cộng thêm (vĩnh viễn & tạm thời), làm choáng, làm chậm, thiêu đốt/vết thương sâu, suy yếu, tổn thương, cào xé/phân tách, lướt/dịch chuyển, ẩn mình, biến hình, nảy sát thương dư và tái kích hoạt. Các nâng cấp phụ thuộc tộc/hệ (Heartsteel/EDM/Hyperpop/Cổ Điển/Producer) và phần thưởng kinh tế ngoài giao tranh chưa kích hoạt.

Cả hai chế độ có bàn hex, tìm đường BFS tránh ô bị chiếm, tầm đánh, giáp/kháng phép, chí mạng (cả kỹ năng vật lý/phép khi có Vô Cực/Găng Bảo Thạch), phá giáp/kháng phép (Cung Xanh/Trượng Hư Vô/Giáp Vai/Nỏ Sét), bù giờ từ giây 30, mana đầy đủ (`hiện tại/tối đa`), theo dõi rõ lượng máu gốc và máu cộng thêm (từ trang bị và kỹ năng/nội tại), tăng chỉ số 1–3 sao theo tham số mô hình, và xử lý ý định đánh cùng tick trước khi xác định chết. Đủ **49 trang bị cơ bản** (**10/10 mảnh + 39/39 đồ ghép**) có rule tường minh trong `set19.json`; Ấn/Tạo Tác/Ánh Sáng báo chưa hỗ trợ. Có ảnh chân dung, icon đồ, thanh máu + lá chắn + mana đầy đủ, bảng trạng thái từng tướng theo thời gian thực và hiệu ứng vùng/đường/hình nón kỹ năng trong diễn biến. Không âm thầm bỏ hiệu ứng đồ hoặc dùng kỹ năng mùa cũ.

Đồ ghép: Kiếm Tử Thần, Shojin, Vô Cực, Cuồng Đao, Trượng Hư Vô, Nanh Nashor, Cung Xanh, Rabadon, Quyền Trượng Thiên Thần, Găng Bảo Thạch, Bùa Xanh, Giáp Tâm Linh, Thú Tượng Thạch Giáp, Vuốt Rồng, Warmog. Nút **Phạm vi hỗ trợ** liệt kê tên bản địa hóa trong tool.

**Chưa tính tộc/hệ, lõi, mở khóa, trạng thái nâng cấp trong trận, tích lũy từ vòng trước hoặc overtime.** Timing tung chiêu, đạn, ưu tiên mục tiêu, mana khi chịu sát thương, chí mạng và tăng chỉ số theo sao có giả định chưa được đối chiếu S19. Elise nhắm địch gây nhiều sát thương nhất rồi kiểm tra địch chắn đầu tiên trên đường hex; chưa tính bề rộng/tốc độ đạn liên tục. Karthus dùng trễ 0,5 giây; ba tia Neeko được gộp cùng tick; Taric tìm đồng minh bị thương trong 2 ô. Các rule này mang nhãn thử nghiệm, chưa phải cơ chế client hoàn chỉnh.

Ảnh gốc của 94 tướng và 140 đồ được lưu trong `frontend/assets/set19`, tổng khoảng 4,3 MB, có URL nguồn và SHA-256 trong hai manifest `sources.json`. Màn hình giả lập chỉ cho chọn 25 đồ có rule, còn ảnh của các đồ khác sẵn để mở rộng. Làm mới asset bằng `scripts/cache_portraits.py` và `scripts/cache_portraits.py --items`; đây là bước phát triển cần mạng/Pillow, người chạy tool không cần tải lại ảnh.

`mechanics-evidence.json` lưu video tham khảo, mốc thời gian và phần chưa xác nhận. Đã đối chiếu thuyết minh và một số khung hình trong [video kỹ năng S19 của Đấu Trường Chân Lý / TFT Cafe](https://www.youtube.com/watch?v=jxLF5EojAwY). Chưa có tham số timing nào được đo đủ điều kiện từ video. Không dùng VFX vòng tròn của một giao tranh có nhiều tướng để suy ra ngay bán kính chiêu của một tướng. Các vùng sáng trong tool phản ánh rule mô hình, không phải VFX client sao chép hoặc kết quả đo frame đã hiệu chuẩn.

Kết quả gồm số thắng/thua/hòa/chưa phân định, tỷ lệ **của mô hình**, sai số lấy mẫu Wilson 95%, sát thương/hồi máu/lá chắn tạo và số lần tung chiêu trung bình; có diễn biến lượt đầu cùng JSON đầu vào, seed, phiên bản và giả định. Sai số lấy mẫu không đo sai số của cơ chế. `live_win_probability` luôn `null`, `live_calibrated` luôn `false`; hết 60 giây không tính thành thua và tỷ lệ trả `null`. Web giới hạn 200 lượt, một job và 15 giây CPU wall time; overlay tối đa 1000 lượt, có nút dừng.

Chạy CLI không cần Qt hoặc Node:

```powershell
python scripts/simulate_set19.py --input examples/simulator-set19.json --output scratch/s19-result.json --trials 1000
python scripts/simulate_set19.py --input examples/simulator-set19.json --output scratch/s19-basic.json --mode basic
```

`set19.json` lưu giá trị từ catalog/tooltip tactics.tools 19.1 và link nguồn; vai trò mana tham khảo bài **Roles Revamped** của Riot. Công thức tăng HP/AD và các thời gian còn thiếu là tham số mô hình, không phải số đo từ trận thật. SHA-256 catalog chuẩn hóa LF chặn chạy sau khi cập nhật dữ liệu nhưng chưa cập nhật rule tương ứng. `coverage.py` tách dữ liệu tra cứu, handler thử nghiệm và cơ chế đầy đủ (hiện 0 entity được xác nhận hoàn chỉnh).

## Engine nguồn cũ để đối chiếu

Adapter legacy chạy trực tiếp mã của [teamfight-simulator](https://github.com/tacticians-academy/teamfight-simulator/tree/a3faa9ec8f278a4a3245ffb17032178f2bc66dad), không gửi bàn đấu hoặc ảnh đến API. Tải và cài dependency lần đầu cần mạng. Mô phỏng sau đó chạy bằng CPU, không tiêu thụ token LLM.

Repo nguồn chỉ cung cấp effect handlers mùa 6 và 6.5. `src/sim/data/imports.ts` trả object rỗng từ mùa 7 trở lên. Adapter Node từ chối S19, hoạt động riêng với mô hình Python S19 ở trên.

## Cài và chạy trên Windows

Cần Git, Python và Node.js có npm. Trong thư mục TFT-Copilot:

```powershell
python scripts/setup_simulator.py
python scripts/run_simulator.py --input examples/simulator-set6.5.json --output scratch/result.json
python scripts/run_simulator.py --audit-set 19 --output scratch/s19-coverage.json
python scripts/benchmark_simulator.py --trials 1000
```

Có thể dùng `.venv\Scripts\python.exe` thay cho `python`. Script cài tải repo vào `scratch/simulator-upstream` (Git bỏ qua), khóa commit và pnpm 8.15.9, dùng lockfile gốc với `--frozen-lockfile --ignore-scripts`. `--source PATH` cho phép dùng checkout khác; script từ chối sửa nội dung không khớp, không ghi đè thay đổi chưa biết. Chạy lại setup là an toàn với hai bản vá đã nhận diện.

Input gồm `set` (6 hoặc 6.5), `trials` (1–2000), `seed` (uint32), `own`, `enemy`, và tùy chọn `augments` (hai danh sách tên tiếng Anh). Mỗi tướng có `apiName` của đúng mùa, `star` (1–3), `items` (ID hoặc apiName, tối đa 3), `pos: [hàng, cột]`. Hàng 0 là tiền tuyến, hàng 3 là hậu tuyến; cột 0–6 nhìn từ phía từng người chơi. Hai bàn có cùng quy ước, adapter xoay bàn đối thủ sang tọa độ engine.

Benchmark gồm sáu bài: Ahri 2★ đối đầu Brand 2★ không đồ; chạy lại seed; đổi bên; Ahri có đồ ID 44/39/19; chuyển Ahri lên hàng trước; Ahri đấu Ahri. **Đây là các bài kiểm soát mùa 6.5, không phải kiểm thử toàn bộ tướng hoặc mọi tương tác.**

## Cách đọc kết quả

- `own_wins`, `enemy_wins`: kết quả engine trong số lượt đã chạy; không phải số trận thật.
- `timeouts`: giao tranh chưa kết thúc trước khoảng 30 giây. Không tính thành thua; có timeout thì `simulated_win_pct` trả `null`.
- `mean_combat_seconds`: thời gian trung bình bên trong mô phỏng. `compute_seconds` chỉ đo vòng chạy trên máy test, chưa gồm thời gian khởi động/cài đặt.
- `units`: số đòn đánh, lần tung chiêu và máu còn lại trung bình của tướng nhập ban đầu. Không phải thống kê mọi đơn vị triệu hồi.
- `insertion_order_results`: tách kết quả theo thứ tự thêm quân hai bên để phát hiện thiên lệch engine; đảo thứ tự xen kẽ không chứng minh đã loại hết thiên lệch.
- `calibrated_against_live: false`: chưa đối chiếu log trận thật. Tăng số lượt chỉ giảm nhiễu ngẫu nhiên của mô hình, không sửa sai cơ chế.

Engine gốc còn TODO về timing, di chuyển, overtime và tương tác. Nó xử lý quân lần lượt, không bảo đảm xử lý hai bên chết đồng thời như game thật. Không dùng kết quả thử nghiệm legacy này để công bố độ chính xác hoặc tỷ lệ thắng mùa 19. Tab **So hai bàn** vẫn giữ `% thắng đối đầu` chưa xác định; tab mới ghi rõ % của mô hình thử nghiệm.

Muốn có S19 đầy đủ cần tiếp tục triển khai từng kỹ năng, cơ chế tộc/hệ, đồ, lõi, triệu hồi, điều kiện riêng; sau đó đối chiếu với các giao tranh thật có đủ trạng thái đầu vào. Bản kiểm kê liệt kê 94 tướng, 49 tộc/hệ, 140 đồ và 357 lõi của snapshot 19.1, đồng thời ghi riêng 7 kỹ năng/25 đồ thử nghiệm.

## Hai bản vá đã lưu

`patches.json` lưu ngữ cảnh và SHA-256 trước/sau, được kiểm tra lúc cài và mỗi lần chạy:

1. Brand 6.5: trả về projectile effect để engine gọi `postCast`, tiêu mana và ghi số lần tung chiêu. Bản gốc trả `undefined` và có thể spam chiêu.
2. Vòng chạy: cho phép xóa delay trước khi reset chỉ số và giữ các delay được reset lập lịch khi khởi tạo giao tranh. Khởi tạo di chuyển/jump sau reset để tránh reset xóa trạng thái vừa tạo.

Adapter nhường microtask giữa các tick để callback kỹ năng chờ delay được chạy trong giao tranh. Không dùng vòng synchronous gốc làm callback promise bị hoãn tới cuối cả trận.

## Kiểm thử

```powershell
$env:QT_QPA_PLATFORM='offscreen'
python -m unittest discover -s tests -v
$env:TFT_SIMULATOR_SOURCE="$PWD/scratch/simulator-upstream"
node --test tests/*.test.cjs tests/*.test.mjs
```

Hai bài integration Node bị skip nếu không đặt `TFT_SIMULATOR_SOURCE`. Test gốc có thể chạy trong checkout nguồn bằng `npx --yes pnpm@8.15.9 exec vitest run --maxWorkers=1 --minWorkers=1`. Với Node 26, đặt `NODE_OPTIONS=--no-experimental-webstorage` trước khi chạy test gốc để tránh xung đột localStorage của happy-dom cũ.

## Nguồn và giấy phép

Repo nguồn khai báo ISC trong `package.json`; dependency `@tacticians-academy/academy-library` 0.33.0 có giấy phép ISC, Copyright 2022 Kyle Coburn. Source được tải riêng và giữ nguyên thông tin nguồn. Các đoạn ngữ cảnh bản vá xuất phát từ repo trên; xem `upstream.json` để biết phiên bản. Giấy phép của TFT-Copilot tiếp tục nằm ở `LICENSE.md`.
