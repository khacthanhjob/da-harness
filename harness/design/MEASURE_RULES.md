# Quy tắc measure phụ của card

Áp dụng khi tạo measure cho card KPI và mọi measure dạng nhãn đi kèm. Mục có mã (K1, K2...) được `harness/scripts/check_model.py` kiểm tra tự động. Chỉ số nào, so với kỳ nào là do project chọn (`cardPeriods`, `lowerIsBetter`...); file này chỉ nói cách tổ chức.

## 1. Cấu trúc một card

Mỗi ô của card có một chỉ số chính và các dòng phụ bên dưới. Một dòng phụ gồm bốn phần:

```text
┌─────────────────────────────────┐
│ Chỉ số A                        │  Tên hiển thị
│ 1.234                           │  Measure chính
│ [Tiêu đề]  [Giá trị]   [Nhãn]   │  Dòng phụ 1
│ [Tiêu đề]  [Giá trị]   [Nhãn]   │  Dòng phụ 2
└─────────────────────────────────┘
                          └ Màu của nhãn
```

| Phần | Lớp measure | Trả về | Ô trong Power BI (Reference labels) |
| --- | --- | --- | --- |
| Tiêu đề | `title` | Chữ, nêu rõ kỳ: "Năm 2024:" | Title |
| Giá trị | `period` | Số, cùng định dạng với measure chính | Value |
| Nhãn | `label` | Chữ: "17% ▲" | Detail |
| Màu | `color` | Mã màu | Detail > Font color > Field value |

`diff` (chênh lệch) và `diff_pct` (chênh lệch %) là measure trung gian, không đặt thẳng lên card.

## 2. Chuỗi phụ thuộc

```text
Measure A ──► period ──► diff ──► diff_pct ──► label
                           └────────────────► color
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
| `color` | `# Color Measure A Diff PY` | `Color PY` | `# Color Diff PY Measure A` | `PY Color` |
| `title` | `# Title PY` | `Card Title` | `# Title PY` | `Card Title` |

- Tên có đủ ba thông tin: lớp, kỳ, chỉ số chính. Tên chỉ số viết y như measure chính.
- Chỉ measure trả về chữ mới mang tên "Label". Measure trả về số thì không, kể cả khi dùng để hiển thị.
- `period`, `diff`, `diff_pct` nằm cùng bảng với measure chính. Các lớp hiển thị nằm ở `labelTable`; không đặt thì cũng cùng bảng.

## 4. Measure nhãn

- **K1.** Nhãn tính từ đúng chỉ số chính và đúng giá trị so sánh của dòng đó.
- **K2.** Màu cũng vậy: lấy từ chênh lệch giữa hai số đang hiện trên dòng, không lấy từ dấu của chính chỉ số hay của giá trị kỳ trước.
- **K3.** Phần trăm thay đổi chia cho **giá trị so sánh**, không chia cho giá trị hiện tại: `DIVIDE(diff, ABS(kỳ so sánh))`. Có `ABS` để dấu vẫn đúng khi kỳ so sánh âm.
- Chỉ số vốn là phần trăm thì nhãn ghi chênh lệch theo **điểm phần trăm** ("2.5 điểm % ▲"), không ghi phần trăm của phần trăm. Từ 20% lên 22% là tăng 2 điểm %, không phải 2% hay 10%.
- Không có kỳ so sánh thì nhãn là "–" và màu trung tính, không hiện "0% ▲". Không đổi thì không có mũi tên.
- Luôn có mũi tên kèm màu. Chỉ số tăng là xấu thì khai báo ở `lowerIsBetter`: mũi tên giữ nguyên, chỉ đổi màu.
- Tiêu đề khớp với cách tính của giá trị: lấy trọn kỳ hay chỉ đến ngày có dữ liệu. Tiêu đề có năm hoặc tháng thì suy ra từ bảng ngày, không lấy số tháng trừ 1 (tháng 1 sẽ thành tháng 0).

## 5. Các loại dòng phụ

| Loại | Giá trị | Nhãn và màu | Cách tạo |
| --- | --- | --- | --- |
| So với kỳ trước | `period` | Có | `build_card.py` |
| So với mục tiêu | Measure mục tiêu | Có, tính từ chênh lệch với mục tiêu | Viết tay theo mục 2–4 |
| Tỷ trọng, tỷ lệ | `DIVIDE(phần, tổng, 0)`, định dạng % | Không, tắt Detail | Viết tay |

Dòng so với kỳ trước luôn tạo bằng script, không viết tay:

```powershell
python harness\scripts\build_card.py --origin "Measure A=Chỉ số A" --validate-dax --apply
```

## 6. Kiểm tra

```powershell
python harness\scripts\check_model.py "source\<Tên báo cáo>.pbix"
```

Báo cáo `.pbip`: xem mục Model Checks trong `harness/README.md`.
