# Quy tắc measure phụ của card

Áp dụng khi tạo measure cho card KPI và mọi measure dạng nhãn đi kèm. Mục có mã (K1, K2...) được `check_model.py` và `check_card_values.py` kiểm tra tự động. Chỉ số nào, so với kỳ nào là do project chọn (`cardPeriods`, `lowerIsBetter`...); file này chỉ nói cách tổ chức.

## 1. Cấu trúc một card

Mỗi ô của card có một chỉ số chính và các dòng phụ bên dưới. Một dòng phụ gồm bốn phần:

```text
┌─────────────────────────────────┐
│ Chỉ số A                        │  Tên hiển thị
│ 1.234                           │  Measure chính
│ LM:   1.2 tỷ (+0.2 tỷ | 17% ▲)  │  Dòng phụ 1
│ LY:   1.6 tỷ (-0.2 tỷ | 13% ▼)  │  Dòng phụ 2
└─────────────────────────────────┘
  └ kỳ  └ giá trị └ thay đổi, có màu
```

| Phần | Lớp measure | Trả về |
| --- | --- | --- |
| Tiêu đề | `title` | Chữ, nêu rõ kỳ: "Năm 2024:" |
| Giá trị | `period` | Số, cùng định dạng với measure chính |
| Giá trị trên card | `compare` | Số, định dạng động: "1.2 tỷ" |
| Thay đổi | `change` | Số (chênh lệch), định dạng động: "(+0.2 tỷ \| 17.0% ▲)" |
| Màu | `color` | Mã màu |

**Bố cục hai bên.** Bên trái chỉ có tên kỳ. Giá trị so sánh và thay đổi đứng **cạnh nhau** ở bên phải, vì người xem đọc hai số này cùng lúc. Không để giá trị dính vào tên kỳ. Các ô (Reference labels):

| Ô | Đặt measure | Hiện ra |
| --- | --- | --- |
| Title | `title` | "Năm 2024:" |
| Value | `compare`, màu trung tính | "1.2 tỷ" |
| Detail | `change`, màu chữ theo `color`, nền trong suốt 100% | "(+0.2 tỷ \| 17.0% ▲)", ngay sau giá trị |

- Layout: Style **Tabular**, Arrangement **Rows**, Value area 15%. Power BI chia phần còn lại **đều** cho tên kỳ và thay đổi, nên Value area càng lớn thì thay đổi càng dễ bị cắt "...". Vẫn bị cắt thì nới rộng ô hoặc bớt số ô trên một hàng: mỗi ô cần khoảng 360 px. Display units để None, Show blank as "–" ở Value và một dấu cách ở Detail.
- Dấu +/- nằm ở giá trị thay đổi. Tỉ lệ không lặp lại dấu, chiều đã có mũi tên. Tỉ lệ từ 1000% trở lên ghi ">999%".
- `compare` và `change` tự rút gọn số theo đơn vị (đổi ở `numberFormats` trong `measure_templates.json`). Đơn vị phải khớp với số chính của card.
- `label` là nhãn chữ, chỉ dùng ở nơi không nhận định dạng động.
- `diff` (chênh lệch) và `diff_pct` (chênh lệch %) là measure trung gian, không đặt thẳng lên card.

## 2. Chuỗi phụ thuộc

```text
Measure A ──► period ──► diff ──► diff_pct ──► change (kèm diff, compare)
                           └────────────────► color
              period ──► compare
title (dùng chung cho mọi card cùng kỳ)
```

- Mỗi chỉ số chính có một bộ riêng cho **từng** kỳ so sánh. Không mượn nhãn, màu hay giá trị của chỉ số khác hoặc kỳ khác.
- Nhãn và màu cùng lấy từ một measure `diff`, nên không thể mũi tên tăng mà màu lại báo giảm.
- Measure sau gọi lại measure trước, không chép lại công thức. Muốn đổi cách tính kỳ so sánh thì chỉ sửa `period`.
- Chỉ số chính đã lọc theo một nhóm thì tạo measure chính riêng cho nhóm đó, rồi tạo cả bộ từ measure ấy.

## 3. Tên và thư mục

Chọn một kiểu bằng `style` và dùng cho cả model. Model đã có sẵn measure thì theo kiểu đang dùng nhiều hơn.

| Lớp | `modern` | Thư mục | `prefix` | Thư mục |
| --- | --- | --- | --- | --- |
| `period` | `Measure A PY` | `PY` | `# PY Measure A` | `PY` |
| `diff` | `Measure A Diff PY` | `DiffPY` | `# Diff PY Measure A` | `PY Diff` |
| `diff_pct` | `Measure A Diff % PY` | `Diff % PY` | `# Diff % PY Measure A` | `PY Diff %` |
| `label` | `# Label Measure A Diff % PY` | `Label Diff %PY` | `# Label Diff PY Measure A` | `PY Label` |
| `compare` | `# Compare Measure A PY` | `Compare PY` | `# Compare PY Measure A` | `PY Compare` |
| `change` | `# Change Measure A PY` | `Change PY` | `# Change PY Measure A` | `PY Change` |
| `color` | `# Color Measure A Diff PY` | `Color PY` | `# Color Diff PY Measure A` | `PY Color` |
| `title` | `# Title PY` | `Card Title` | `# Title PY` | `Card Title` |

- Tên có đủ ba thông tin: lớp, kỳ, chỉ số chính. Tên chỉ số viết y như measure chính.
- Chỉ measure trả về chữ mới mang tên "Label". Measure trả về số thì không, kể cả khi dùng để hiển thị.
- `period`, `diff`, `diff_pct` nằm cùng bảng với measure chính. Các lớp hiển thị nằm ở `labelTable`; không đặt thì cũng cùng bảng.

## 4. Số trên card là số, không phải chữ

- `FORMAT()` biến số thành chữ: dấu thập phân bị cố định, không đổi theo ngôn ngữ của người xem, không sắp xếp hay tính tiếp được. Vì vậy `compare` và `change` **trả về số**; đơn vị, dấu, tỉ lệ và mũi tên nằm trong **định dạng động** (Format: Dynamic).
- Rút gọn số bằng dấu phẩy đặt **trước** dấu thập phân: `#,0,,,.0" tỷ"`. Viết `#,0.0,,,` thì số không được rút gọn trên card.
- Tỉ lệ và điểm phần trăm buộc phải ghép vào chuỗi định dạng dưới dạng chữ. Khi đó dùng `FORMAT(…, …, USERCULTURE())` để dấu thập phân theo ngôn ngữ của người xem, không ghi cố định `"en-US"`.
- Không bật Display units ở ô có định dạng động, vì số sẽ bị rút gọn hai lần.

**Nội dung của thay đổi:**

- **K1.** Nhãn tính từ đúng chỉ số chính và đúng giá trị so sánh của dòng đó.
- **K2.** Màu cũng vậy: lấy từ chênh lệch giữa hai số đang hiện trên dòng, không lấy từ dấu của chính chỉ số hay của giá trị kỳ trước.
- **K3.** Phần trăm thay đổi chia cho **giá trị so sánh**, không chia cho giá trị hiện tại: `DIVIDE(diff, ABS(kỳ so sánh))`. Có `ABS` để dấu vẫn đúng khi kỳ so sánh âm.
- Chỉ số vốn là phần trăm thì chênh lệch ghi theo **điểm phần trăm**: từ 20% lên 22% là "(+2.0 điểm % | 10.0% ▲)", không ghi "+2%".
- Không có kỳ so sánh thì giá trị là "–", bỏ trống thay đổi, không hiện "0% ▲". Không đổi thì không có mũi tên.
- Luôn có mũi tên kèm màu. Chỉ số tăng là xấu thì khai báo ở `lowerIsBetter`: mũi tên giữ nguyên, chỉ đổi màu.
- Tiêu đề khớp với cách tính của giá trị: lấy trọn kỳ hay chỉ đến ngày có dữ liệu. Tiêu đề có năm hoặc tháng thì suy ra từ bảng ngày, không lấy số tháng trừ 1 (tháng 1 sẽ thành tháng 0).

## 5. Các loại dòng phụ

| Loại | Giá trị | Nhãn và màu | Cách tạo |
| --- | --- | --- | --- |
| So với kỳ trước | `period` | Có | `build_card.py` |
| So với mục tiêu | Measure mục tiêu | Có, tính từ chênh lệch với mục tiêu | Viết tay theo mục 2–4 |
| Tỷ trọng, tỷ lệ | `DIVIDE(phần, tổng, 0)`, định dạng % | Không | Viết tay |

Dòng so với kỳ trước luôn tạo bằng script, không viết tay:

```powershell
python harness\scripts\build_card.py --origin "Measure A=Chỉ số A" --validate-dax --apply
```

## 6. Kiểm tra ngữ nghĩa sau khi dựng card

Dựng hoặc sửa card xong thì **luôn** kiểm tra dòng phụ có mâu thuẫn với measure chính không. Card chỉ được giao khi không còn mục K1–K8; K9 thì xem và quyết định.

| Mã | Mâu thuẫn |
| --- | --- |
| K1–K3 | Nhãn, màu hoặc phép chia sai công thức (mục 4) |
| K4 | Giá trị so sánh trên dòng phụ thuộc về chỉ số khác |
| K5 | Measure chính phụ thuộc ngược vào nhãn, màu hoặc chữ của dòng phụ. Measure chính không bao giờ dùng measure phụ |
| K6 | Thay đổi không khớp số chính và giá trị so sánh, ví dụ giá trị là tháng trước mà thay đổi tính theo năm trước, hoặc khác đơn vị |
| K7 | Mũi tên ngược chiều; tăng và giảm cùng màu; màu ngược với `lowerIsBetter` |
| K8 | Có thay đổi mà không có giá trị so sánh, hoặc ngược lại |
| K9 | (Nhắc) Hai dòng ghi kỳ khác nhau nhưng cùng một giá trị so sánh, ví dụ chọn cả năm thì dòng "tháng trước" lại hiện số năm trước. Tên kỳ phải đổi theo cách tính, hoặc để dòng đó trống |

K1–K5 xem công thức. K6–K9 tính số thật ở năm khoảng ngày (tháng dở, trọn tháng, từ đầu năm, 7 ngày, một tháng năm trước), vì lỗi thường chỉ lộ ra ở một loại kỳ. `build_card.py --report` tự chạy sau khi thêm card; chạy lại bằng tay, cần báo cáo đang mở:

```powershell
python harness\scripts\check_card_values.py "source\<Tên báo cáo>.Report"
```

Script chỉ đọc, không áp dụng bộ lọc của báo cáo. Vẫn phải tự xem: tên chỉ số có đúng với measure không, và kỳ ghi trên dòng phụ có đúng với cách tính không. K6 chỉ biết hai bên khớp nhau, không đọc được chữ "Năm 2024".

Chỉ có `.pbix`, không mở Power BI Desktop (K1–K5):

```powershell
python harness\scripts\check_model.py "source\<Tên báo cáo>.pbix"
```

Báo cáo `.pbip`: xem mục Model Checks trong `harness/README.md`.
