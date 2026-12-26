# Quy tắc thiết kế báo cáo Power BI

Quy tắc chung cho mọi dashboard: cách trình bày, không phải nội dung. Mục có mã (T1, L1...) được `harness/scripts/check_report_design.py` kiểm tra tự động; các mục còn lại phải tự xem.

## 0. Nội dung do project quyết định

- Không tự thêm chỉ số, kỳ so sánh, mục tiêu, ngưỡng tốt/xấu hay kết luận mà người dùng chưa nêu. Thiếu thì hỏi.
- Chỉ dùng measure có trong model hoặc được người dùng yêu cầu tạo. Ví dụ trong tài liệu harness không phải là gợi ý chỉ số.
- Lựa chọn riêng nằm trong `harness.json` của project: `theme`, `language`, `periods`, `cardPeriods`, `lowerIsBetter`... Quy tắc riêng viết trong file mà `designRules` trỏ tới; khi khác file này thì theo file riêng.

## 1. Theme

- Dùng theme khai báo ở `theme`. Không khai báo thì giữ theme báo cáo đang có; không tự đặt theme mới.
- Màu và font lấy từ theme. Không gõ mã màu riêng cho từng visual, trừ màu mang ý nghĩa cố định (tốt/xấu, thương hiệu).
- Một đối tượng giữ một màu trên mọi trang.
- Không dùng màu làm dấu hiệu duy nhất: tăng/giảm cần thêm dấu +/− hoặc mũi tên.

## 2. Tên chart

- **T1.** Mọi chart, bảng và bản đồ phải bật tiêu đề và tự đặt tên. Không để trống, không dùng tên Power BI tự sinh.
- **T2.** Tên phải đủ để hiểu khi chụp riêng chart đó gửi đi: **[Chỉ số] theo [chiều phân tích] [phạm vi/so sánh] (đơn vị)**. Script nhắc khi tên ngắn hơn 4 từ (đổi ở `minTitleWords`).
- **T3.** Không có hai chart trùng tên trên cùng một trang.
- **T4.** Không lặp từ liền nhau ("theo theo"). Script không bắt được lỗi chính tả khác, cần đọc lại.
- **T5.** Không dùng tên phụ (sub title) dưới tên chart: tên chart tự nói đủ. Power BI hay tự sinh tên phụ và một số theme bật sẵn, nên `sync_layout.py` tắt hẳn ở từng chart (đổi ở `chartSubtitles`).
- Viết bằng ngôn ngữ ở mục `language`. Viết hoa chữ đầu câu, không viết tắt nội bộ, dùng thống nhất một thuật ngữ.
- Chart có so sánh phải nói rõ so với kỳ nào, trọn kỳ hay chỉ đến ngày có dữ liệu.
- Thẻ KPI phải có nhãn chỉ số, đơn vị và kỳ so sánh (nếu có so sánh).
- Card có chỉ số con tạo bằng `harness/scripts/build_card.py`. Tiêu đề, nhãn ▲▼ và màu lấy từ measure; không gắn quy tắc màu bằng tay ở từng card. Cách tổ chức các measure này: `MEASURE_RULES.md`.

| Chưa đạt | Đạt |
| --- | --- |
| [Chiều] | [Chỉ số] theo [chiều] ([đơn vị]) |
| [Chỉ số] | [Chỉ số] theo [mốc thời gian] ([đơn vị]) |
| [Chỉ số] so sánh | [Chỉ số] theo [mốc thời gian], [kỳ này] so với [kỳ so sánh] ([đơn vị]) |

## 3. Bố cục

Đọc từ trên xuống, từ tổng quan đến chi tiết. Vùng nào không phục vụ câu hỏi của trang thì bỏ, không thêm nội dung cho đủ khung:

```text
┌──────────────────────────────────────────────┐
│ Tên trang                             Bộ lọc │
├──────────────────────────────────────────────┤
│ Tổng quan                                    │  Câu trả lời chính
├──────────────────────────────────────────────┤
│ Phân tích                                    │  Vì sao?
├──────────────────────────────────────────────┤
│ Chi tiết                                     │  Cụ thể là gì?
└──────────────────────────────────────────────┘
```

- **L1.** Không visual nào tràn ra ngoài trang.
- **L2.** Các chart không đè lên nhau. Trường hợp cố ý chuyển qua lại bằng bookmark thì bỏ qua cảnh báo.
- **L3.** Mép trái và mép trên phải thẳng hàng. Lệch 1–4 px là lỗi căn, không phải chủ ý.
- **L4.** Tối đa 8 chart, bảng, bản đồ mỗi trang (đổi ở `maxChartsPerPage`). Nhiều hơn thì tách trang hoặc dùng drill-through.
- **L5.** Mọi trang rộng đúng 1920 px (đổi ở `pageWidth`). Chiều cao không cố định: đặt theo nội dung, bằng mép dưới của visual cuối cùng cộng lề 24 px. Thiếu chỗ thì tăng chiều cao, không ép nhỏ hay dồn sát chart. Trang tooltip (hẹp hơn 800 px) không áp dụng.
- **L6.** Các chart, bảng và card cạnh nhau luôn cách nhau ít nhất 16 px, cả ngang lẫn dọc (đổi ở `visualGap`). Dùng cùng một khoảng cách trong cả báo cáo.
- **L7.** Trong bảng và ma trận, cột **bổ nghĩa** cho measure ngay trước nó (tỷ trọng, % thay đổi của chính measure đó) phải đứng sát measure ấy: measure canh phải, cột bổ nghĩa canh trái và hẹp lại còn 64 px (đổi ở `companionColumnWidth`), tiêu đề cột canh theo số. Ví dụ: `528M` `80.9%` `-23.3%`.
  - Tỷ lệ tính từ hai chỉ số khác nhau là chỉ số riêng, không phải cột bổ nghĩa: giữ khoảng cách và cách canh như các cột khác.
  - **Mỗi chỉ số một màu nền:** measure và các cột bổ nghĩa của nó dùng chung một dải màu, vì cùng nói về một chỉ số. Chỉ số khác thì màu khác, nhất là khi đứng cạnh nhau. Ô không có giá trị ở cột bổ nghĩa thì không tô.
  - Đặt cột bổ nghĩa ngay sau measure của nó, không xen cột khác vào giữa. Sửa và kiểm tra bằng `pair_columns.py`.
- **L8.** Phần tiêu đề và bộ lọc cách chart hoặc card đầu tiên **32 px** (đổi ở `headerGap`), gấp đôi khoảng cách giữa các chart, để mắt tách ngay phần điều khiển với phần số liệu. Tính từ mép dưới của bộ lọc; dòng cập nhật dữ liệu có thể nằm trong khoảng này. Chỉnh bằng `header_gap.py`: cả phần nội dung dời xuống cùng nhau và trang cao thêm, không ép nhỏ chart.
- **L9.** Hàng bộ lọc xếp từ trái sang phải theo thứ tự: **nút bấm**, rồi **dropdown**, cuối cùng là **bộ lọc ngày ở góc phải**, sát lề trang. Hai nhóm cách nhau rộng hơn hai bộ lọc trong cùng một nhóm. Mọi bộ lọc theo bảng ngày (khoảng ngày, tháng, năm) đều là bộ lọc ngày.
- **L10.** Đầu trang có **hai hàng**. Hàng một: logo, tên trang, thanh chọn trang ở góc phải. Hàng hai: bộ lọc. Không đặt bộ lọc lên hàng một. Báo cáo chỉ có một trang thì bỏ thanh chọn trang.
  - Logo, tên trang và thanh chọn trang nằm **giữa cùng một đường ngang**; logo thẳng lề trái với card đầu tiên. Canh theo **hình và chữ nhìn thấy**, không theo khung: ảnh logo thường có viền trống, bù bằng `header.logoOffset`.
  - Sau khi dựng hoặc sửa đầu trang, chụp lại trang (`desktop_bridge.py screenshot`) và nhìn tận mắt logo, chữ, bộ lọc; script chỉ kiểm tra được vị trí khung.
- **L11.** Có nhiều nhóm nút thì phải nhìn ra ngay nút nào thuộc nhóm nào:
  - mỗi nhóm có **nhãn ở trên**, cùng kiểu chữ với nhãn của dropdown, nói rõ nhóm lọc theo gì;
  - trong một nhóm các nút sát nhau 8 px, **hai nhóm cách nhau 32 px**;
  - mọi nhóm dùng chung một kiểu nút. Không phân biệt bằng màu nền, vì màu dùng để chỉ nút đang chọn.
- **L12.** Mọi đối tượng cùng loại có **góc bo bằng nhau**. Khung bo **theo theme**, đối tượng nhỏ bo ít hơn (đổi ở `cornerRadius`):

  | Loại | Đối tượng | Góc bo | Ví dụ khi theme bo 10 px |
  | --- | --- | --- | --- |
  | Khung (`panel`) | Chart, bảng, ma trận, bản đồ, card | Như chart trong theme | 10 px |
  | Điều khiển (`control`) | Nút lọc, nút bấm, thanh chọn trang | 60% của khung | 6 px |
  | Ô nhập (`input`) | Dropdown | 40% của khung | 4 px |

  - Cùng một số px, đối tượng nhỏ trông tròn hơn đối tượng lớn; bo ít lại thì cả trang nhìn cùng độ mềm. Bo cả bốn góc như nhau.
  - Dùng kiểu **Rounded rectangle (px)**, không dùng kiểu **(%)**: tính theo % thì card cao thấp khác nhau sẽ bo khác nhau.
  - Logo, ảnh, đường kẻ và nút có hình riêng (tròn, mũi tên) giữ nguyên. Ô nhập của bộ lọc ngày luôn vuông: Power BI chưa có chỗ chỉnh.
  - `sync_layout.py` áp dụng cho cả báo cáo; card mới tạo cũng chạy lại script này.
- **L13.** Hàng bộ lọc **gọn và thẳng hàng**:
  - mọi nhãn trên một đường ngang, mọi ô chọn và nút bắt đầu trên một đường ngang; nhãn sát ngay trên ô của nó;
  - canh theo **ô nhìn thấy**, không theo khung visual: ô đầu tiên thẳng mép trái của card, ô ngày cuối cùng thẳng mép phải. Power BI chừa sẵn vài px quanh ô, bù bằng `header.filterInset`;
  - hai dropdown cách nhau 16 px, bằng khoảng cách giữa các chart;
  - dùng nhãn có sẵn của slicer (**Slicer header**), không dùng tiêu đề của visual: tiêu đề lệch với ô và theme thường chèn thêm khoảng trống bên dưới.
  - `header_rows.py` làm sẵn các việc này. Sau đó vẫn chụp lại trang để nhìn: ô ngày rộng theo cỡ chữ, nên đổi font có thể phải chỉnh `filterInset`.
- **L14.** Bảng và ma trận **không cuộn ngang**: người xem phải thấy hết các cột trong khung. Theo thứ tự ưu tiên:
  1. chia lại độ rộng cột cho vừa khung và cho tiêu đề cột xuống dòng (`fit_tables.py` làm sẵn). Số không được xuống dòng;
  2. bỏ bớt cột ít dùng, hoặc nới rộng bảng hết chiều ngang của trang;
  3. trường có nhiều giá trị, nhất là ngày, đặt ở **hàng**, không trải theo cột. Cuộn dọc thì được.

  Script ước lượng theo tiêu đề và cỡ chữ, không đọc số liệu; sau khi chạy thì chụp lại trang để nhìn.
- **L15.** Nhóm nút lọc đang **không lọc gì thì mọi nút đều sáng**, để người xem hiểu là đang tính tất cả. `header_rows.py` làm sẵn, kèm nút **All** ở đầu nhóm (đổi chữ ở `header.selectAllButton`):
  - đang sáng hết, bấm một nút là **bỏ** nút đó ra;
  - muốn xem riêng một nút: bấm All để tắt hết, rồi bấm nút đó. Bấm All lần nữa để quay lại tất cả;
  - nhóm nút luôn bắt buộc chọn một (Force selection) thì giữ nguyên.
- Lề trang 24 px. Trang cao hơn màn hình thì đặt **View > Page view > Fit to width** để cuộn dọc mà chữ không bị thu nhỏ.
- Các KPI cùng hàng có cùng kích thước. Bộ lọc nằm cùng một chỗ trên mọi trang.
- Mỗi trang trả lời một câu hỏi chính; chart quan trọng nhất lớn nhất và nằm phía trên bên trái.

### Đầu trang

Mọi trang có cùng một phần đầu trang, cùng vị trí và kích thước:

```text
┌────────┬────────────────────────────┬────────────────────────┐
│  Logo  │ Tên trang                  │ Trang 1 Trang 2 Trang 3│
├────────┴───┬────────────┬───────────┴────────────┬───────────┤
│ Nút bấm    │ Dropdown   │                        │ Lọc ngày  │
├────────────┴────────────┴────────────────────────┴───────────┤
│ Dữ liệu mới nhất: dd/MM/yyyy                                 │
└──────────────────────────────────────────────────────────────┘
```

- Tạo và đồng bộ bằng `harness/scripts/header_rows.py`, cấu hình ở mục `header` trong `harness.json`. Không kéo tay từng trang.
- **D1.** Trang nào có dữ liệu cũng có **dòng cập nhật dữ liệu** ở đầu trang, canh trái theo lề trang, nằm giữa khoảng cách giữa phần tiêu đề, bộ lọc và chart đầu tiên (đổi sang phải ở `corner`), cùng một chỗ trên mọi trang: `Dữ liệu mới nhất: 24/12/2026 (2 ngày trước)`. Khai báo ở `updateLine`, tạo bằng `update_line.py`.
  - Ghi ngày cuối **có dữ liệu**, không phải lúc bấm Refresh, kèm số ngày đã qua để thấy ngay dữ liệu có bị trễ không.
  - Mỗi trang dùng ngày của đúng nguồn dữ liệu trên trang đó. Trang dùng nhiều nguồn thì lấy nguồn cũ nhất.
  - Lấy ngày cuối của **toàn bộ** dữ liệu: `CALCULATE(MAX(...), REMOVEFILTERS())`. Nếu chỉ bỏ lọc bảng ngày, dòng này đổi theo các bộ lọc khác đang chọn.
  - Không lấy ngày lớn nhất của bảng ngày: bảng này thường có sẵn cả những ngày chưa tới.
- Bộ lọc ở đầu trang đồng bộ lựa chọn giữa các trang (**View > Sync slicers**).
- Ảnh nền không vẽ sẵn tên trang hay khung chart, để còn đồng bộ được.

### Font và cỡ chữ

- **F1.** Mỗi loại chữ dùng một cỡ trong cả báo cáo, theo bảng dưới (đổi ở mục `fontSizes` trong `harness.json`).
- **F2.** Cùng một bộ lọc thì cùng vị trí và kích thước trên mọi trang.
- **F3.** Cả báo cáo dùng tối đa hai font: **font tiêu đề** cho chữ gọi tên (`titleFontFamily`), **font nội dung** cho số và mọi chữ còn lại (`fontFamily`). Không khai báo thì theo theme, nhưng vẫn phải thống nhất.

| Loại chữ | Mục trong `fontSizes` | Cỡ (pt) | Font | Đậm |
| --- | --- | --- | --- | --- |
| Tên trang | `pageTitle` | 24 | Tiêu đề | Có |
| Số chính của card | `cardValue` | 24; card quan trọng nhất 32 | Nội dung | Có |
| Nhãn bộ lọc | `filterLabel` | 13 | Tiêu đề | Có |
| Giá trị bộ lọc | `filterValue` | 12 | Nội dung | Không |
| Tên chart, tên bảng | `chartTitle` | 12 | Tiêu đề | Có |
| Tên chỉ số trong card | `cardLabel` | 12 | Tiêu đề | Không |
| Dòng phụ của card | `cardText` | 11 | Nội dung | Chỉ phần thay đổi |
| Trục, chú giải, nhãn số, tên phụ của chart (nếu dùng) | `chartText`, `chartSubtitle` | 11 | Nội dung | Không |
| Chữ trong bảng | `tableText` | 11 | Nội dung | Tiêu đề cột và dòng tổng |
| Dòng cập nhật dữ liệu | `updateText` | 10 | Nội dung | Không |

- Tên bảng và tên chart cùng một cỡ. Theme thường để hai cỡ khác nhau; script kiểm tra đọc cả theme nên sẽ báo.
- Phân cấp bằng cỡ và độ đậm theo bảng, không bằng font thứ ba, chữ nghiêng, gạch chân hay viết hoa toàn bộ.
- Chữ không vừa chỗ thì nới visual, rút ngắn chữ hoặc rút gọn số; không giảm cỡ riêng cho một visual.
- Số chính của các card cùng hàng có cùng cỡ. `sync_layout.py` không tự đổi `cardValue`, trừ khi khai báo trong `harness.json`.
- Đặt font và cỡ trong theme trước, rồi chạy `sync_layout.py` để xoá các chỗ đặt riêng còn lệch.

### Khoảng trắng bên trong visual

Khoảng cách **giữa** các visual luôn giữ (L6); khoảng trắng **bên trong** visual thì giảm tối đa để dành chỗ cho dữ liệu. `sync_layout.py` áp dụng cho cả báo cáo, `build_card.py` áp dụng cho card mới.

| Chỗ trống | Giá trị | Đổi ở |
| --- | --- | --- |
| Lề trong của chart, bảng | Trên, dưới 8 px; hai bên 12 px | `chartSpace`: `top`, `bottom`, `side` |
| Quanh tên chart và đường kẻ | 4 px | `chartSpace`: `titleGap` |
| Trên vùng vẽ | 6 px | `chartSpace`: `plotGap` |
| Khe giữa các cột, thanh | 25% | `chartSpace`: `barGap` |
| Lề trong của card; giữa số chính và dòng phụ | 10 và 14 px; 4 px | `compactCards` |

- Card cao vừa nội dung: khoảng 96 px cộng 22 px cho mỗi dòng phụ (cỡ chữ mặc định). Card cũ còn trống phía dưới thì giảm chiều cao rồi kéo các visual bên dưới lên.
- Bỏ tên trục khi tên chart đã nói rõ, bỏ chú giải khi chỉ có một chuỗi dữ liệu. Đã gắn nhãn số cho mọi điểm thì ẩn trục giá trị.
- Bảng ít dòng thì giảm chiều cao cho vừa số dòng, không để khung trống.
- Không giảm đến mức chữ bị cắt "..." hoặc nhãn đè nhau; khi đó nới rộng visual.

## 4. Khả năng tiếp cận

- **A1.** Mọi chart có văn bản thay thế (**Format > General > Alt text**), một câu nêu chart cho biết điều gì. Người dùng trình đọc màn hình chỉ nghe được phần này.

## 5. Chọn loại chart

| Cần thể hiện | Dùng | Tránh |
| --- | --- | --- |
| Xu hướng theo thời gian | Đường | Tròn |
| So sánh, xếp hạng | Thanh ngang, sắp giảm dần | Treemap khi cần so chính xác |
| Tỷ trọng, tối đa 5 phần | Donut hoặc thanh 100% | Tròn nhiều hơn 5 phần |
| Thực hiện so với kế hoạch | Cột kèm đường mục tiêu | Hai chart rời nhau |
| Quan hệ giữa hai chỉ số | Scatter | Hai trục Y |
| Tra số cụ thể | Bảng, ma trận | Chart gắn nhãn kín mọi điểm |

- Trục giá trị của chart cột và thanh bắt đầu từ 0.
- Số liệu rút gọn thống nhất trong một trang (cùng triệu hoặc cùng tỷ), tối đa 1–2 số thập phân.

## 6. Kiểm tra trước khi giao

**Không refresh dữ liệu khi không cần.** Chỉ refresh khi:

- cần lấy dữ liệu mới nhất, hoặc
- vừa đổi cột tính toán, bảng tính toán hay truy vấn nguồn, vì số của các phần đó còn cũ cho tới khi refresh.

Sửa bố cục, định dạng hoặc measure thì không refresh, kể cả khi Power BI Desktop hiện thanh **Refresh now**: refresh tốn thời gian, làm nặng nguồn dữ liệu và để lại thay đổi chưa lưu. Khi thật sự cần, chạy `python harness\scripts\desktop_bridge.py refresh "source\<report>.Report"`, chờ xong rồi mới kiểm tra số và chụp trang.

```powershell
python harness\scripts\check_report_design.py "source\<Tên báo cáo>.pbix"
```

Script đọc được `.pbix` và thư mục `.Report` (định dạng PBIR), chỉ đọc, không sửa báo cáo. `LỖI` phải sửa hết; `NHẮC` cần xem lại từng mục.
