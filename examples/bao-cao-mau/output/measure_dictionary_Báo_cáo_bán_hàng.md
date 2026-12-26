# Từ điển measure: Báo cáo bán hàng

151 measure, 151 chưa có mô tả. 91 có vẻ không dùng.

File này được sinh tự động. Muốn sửa mô tả, sửa thuộc tính Description của measure trong Power BI rồi chạy lại.

## BOD Measure

### # Label PY Year

_Chưa có mô tả._

- Dùng ở: Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / cardVisual; Tooltip Revenue / cardVisual; Tổng quan / cardVisual

```dax
"Năm " & SELECTEDVALUE('Date'[Year]) - 1 & ":"
```

### # Max Year

_Chưa có mô tả._

- Định dạng: `0`
- Dùng ở: có vẻ không dùng

```dax
MAX('Date'[Year])
```

### # Min Year

_Chưa có mô tả._

- Định dạng: `0`
- Dùng ở: có vẻ không dùng

```dax
MIN('Date'[Year])
```

### # Next Target

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng
- Dựa trên: # Dynamic Max year value, CAGR Formula

```dax
[# Dynamic Max year value] * [CAGR Formula]
```

### # Sum Remaining Receivable

_Chưa có mô tả._

- Định dạng: `#,0.00`
- Dùng ở: Công nợ / card; Công nợ / cardVisual; Công nợ / pivotTable

```dax
CALCULATE (
    SUM ( dim_receivables_detail[remaining_receivable] ),
    dim_receivables_detail[remaining_receivable] <> 0
)
```

### # YoY Sum Net Revenue Traditional

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum net_revenue traditional channel

```dax
CALCULATE([# Sum net_revenue traditional channel], 
    SAMEPERIODLASTYEAR('Date'[Date])
)
```

### % Menu Ratio

_Chưa có mô tả._

- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: Công nợ / cardVisual
- Dựa trên: # Sum Remaining Receivable

```dax
DIVIDE(
[# Sum Remaining Receivable],
CALCULATE([# Sum Remaining Receivable],ALLSELECTED(dim_receivables_detail)))
```

### CAGR Formula

_Chưa có mô tả._

- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Dynamic Max year value, # Max Year, # Min Year, # Min year value

```dax
DIVIDE([# Dynamic Max year value],[# Min year value])^(1/([# Max year]-[# Min year] + 1)) - 1
```

### Denominator Check

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Remaining Receivable

```dax
CALCULATE([# Sum Remaining Receivable],ALLSELECTED(dim_receivables_detail[Menu]))
```

### Measure

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng

```dax

```

### _Menu Sort Value

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng

```dax
MAX(dim_receivables_detail[menu_sort])
```

### # Dynamic Max year value

_Chưa có mô tả._

- Thư mục: CAGR
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Net Revenue, # Sum Profit, # Sum Revenue

```dax
VAR SelectedDim = SELECTEDVALUE( 'Parameter Measure'[Parameter Fields])
VAR Result =
SWITCH( SelectedDim
    , "'Measure'[# Revenue]", [# Sum Revenue]
    , "'Measure'[# Net Revenue]" , [# Sum Net Revenue]
    , "'BOD Measure'[# Sum Profit]" , [# Sum Profit]
// ... add the other measures that can be on a pareto chart
)
RETURN
Result
```

### # Min year value

_Chưa có mô tả._

- Thư mục: CAGR
- Dùng ở: có vẻ không dùng
- Dựa trên: # Min Year, # Sum Profit

```dax
var a = 1
return
CALCULATE([# Sum Profit], filter('Date',min('Date'[Year]) = [# Min Year]))
```

### # Diff YoY Sum Cost

_Chưa có mô tả._

- Thư mục: Diff YoY
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Cost, # YoY Sum Cost

```dax
[# Sum Cost] - [# YoY Sum Cost]
```

### # Diff YoY Sum Profit

_Chưa có mô tả._

- Thư mục: Diff YoY
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Profit, # YoY Sum Profit

```dax
[# Sum Profit] - [# YoY Sum Profit]
```

### # PY Sum Cost

_Chưa có mô tả._

- Thư mục: PY
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Cost

```dax
CALCULATE([# Sum Cost], PREVIOUSYEAR('Date'[Date]))
```

### # PY Sum Profit

_Chưa có mô tả._

- Thư mục: PY
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Profit

```dax
CALCULATE([# Sum Profit], PREVIOUSYEAR('Date'[Date]))
```

### # Diff PY Sum Cost

_Chưa có mô tả._

- Thư mục: PY Diff
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # PY Sum Cost, # Sum Cost

```dax
[# Sum Cost] - [# PY Sum Cost]
```

### # Diff PY Sum Profit

_Chưa có mô tả._

- Thư mục: PY Diff
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # PY Sum Profit, # Sum Profit

```dax
[# Sum Profit] - [# PY Sum Profit]
```

### # Label Diff PY Sum Cost

_Chưa có mô tả._

- Thư mục: PY Label
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff PY Sum Cost, # PY Sum Cost

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# PY Sum Cost]
        VAR targetdiffamount = [# Diff PY Sum Cost]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "#,##0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff PY Sum Profit

_Chưa có mô tả._

- Thư mục: PY Label
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff PY Sum Profit, # PY Sum Profit

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# PY Sum Profit]
        VAR targetdiffamount = [# Diff PY Sum Profit]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "#,##0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Sum Cost

_Chưa có mô tả._

- Thư mục: Sum
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng

```dax
SUM(Sales[CostPrice])
```

### # Sum Profit

_Chưa có mô tả._

- Thư mục: Sum
- Định dạng: `0.00`
- Dùng ở: gián tiếp

```dax
SUM(Sales[Gross_Profit])
```

### # YoY Sum Cost

_Chưa có mô tả._

- Thư mục: YoY
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # MaxDate, # Sum Cost

```dax
var YoY_Maxdate = [# MaxDate]-365 
RETURN
CALCULATE([# Sum Cost], 

        SAMEPERIODLASTYEAR('Date'[Date])
)
```

### # YoY Sum Profit

_Chưa có mô tả._

- Thư mục: YoY
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # MaxDate, # Sum Profit

```dax
var YoY_Maxdate = [# MaxDate]-365 
RETURN
CALCULATE([# Sum Profit], 
    SAMEPERIODLASTYEAR('Date'[Date])
    
)
```

## Counties

### Label selected tooltip

_Chưa có mô tả._

- Định dạng: `text`
- Dùng ở: Tooltip Revenue / card

```dax
COALESCE(
    IF(HASONEVALUE(CustomerGroups[CustomerGroupName]), SELECTEDVALUE(CustomerGroups[CustomerGroupName])),
    IF(HASONEVALUE(CustomerGroups[CustomerGroupID]),   SELECTEDVALUE(CustomerGroups[CustomerGroupID])),
    IF(HASONEVALUE(Counties[CountyName]),              SELECTEDVALUE(Counties[CountyName])),
    IF(HASONEVALUE(Products[ProductName]),             SELECTEDVALUE(Products[ProductName])),
    IF(HASONEVALUE(Customers[CustomerName]),           SELECTEDVALUE(Customers[CustomerName])),
    IF(HASONEVALUE(Products[ProductID]),               SELECTEDVALUE(Products[ProductID])),
    IF(HASONEVALUE(Provinces[ProvinceFullName]),       SELECTEDVALUE(Provinces[ProvinceFullName]))
)
```

## Dashboard BOD

### # Contribution in Sum Revenue of Traditional Channel

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Net Revenue, # Sum net_revenue traditional channel

```dax
DIVIDE([# Sum net_revenue traditional channel],[# Sum Net Revenue],0)
```

### # Sum Net Revenue Last Month Traditional Channel

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum net_revenue traditional channel

```dax
CALCULATE(
    [# Sum net_revenue traditional channel],
    PREVIOUSMONTH('Date'[Date])
)
```

### # Sum net_revenue traditional channel

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Net Revenue

```dax
CALCULATE([# Sum Net Revenue], CustomerGroups[level1] = "Kênh truyền thống")
```

## Label

### # Label County Coverage

_Chưa có mô tả._

- Dùng ở: Phạm vi hiện diện / card
- Dựa trên: # Label Coverage

```dax
Var province = SELECTEDVALUE(Provinces[Province]) 
var result = if(province = BLANK(),"Tổng cộng",province) 
RETURN
result & ": " & [# Label Coverage]
```

### # Label Coverage

_Chưa có mô tả._

- Dùng ở: gián tiếp
- Dựa trên: # Count County, # Count County Have Customer

```dax
[# Count County Have Customer] & " /" & [# Count County] & " quận,huyện"
```

### # Label Have Customer

_Chưa có mô tả._

- Dùng ở: gián tiếp

```dax
IF(
    HASONEVALUE(Counties[CountyName]),
    "Có",
    BLANK()
)
```

### # Label Province Coverage

_Chưa có mô tả._

- Dùng ở: Phạm vi hiện diện / card
- Dựa trên: # Count Province, # Count Province Have Customer

```dax
[# Count Province Have Customer] & " /" & [# Count Province] & " Tỉnh"
```

### # Label Update data

_Chưa có mô tả._

- Thư mục: Label
- Dùng ở: Báo cáo / multiRowCard; Công nợ / multiRowCard; Khu vực / multiRowCard; Khách hàng / multiRowCard; Khách mới & rời bỏ / multiRowCard; Nhà máy / multiRowCard; Nhóm hàng / multiRowCard; Phạm vi hiện diện / multiRowCard; Tổng quan / multiRowCard

```dax
"Dữ liệu mới nhất: " & 
FORMAT(CALCULATE(MAX(Sales[Date]), REMOVEFILTERS('Date')), "dd/MM/yyyy") & 
" (" & 
DATEDIFF(CALCULATE(MAX(Sales[Date]), REMOVEFILTERS('Date')), TODAY(), DAY) & 
" ngày trước)"
```

### # Label Year

_Chưa có mô tả._

- Thư mục: Label
- Dùng ở: có vẻ không dùng

```dax
"Năm " & SELECTEDVALUE('Date'[Date].[Year])
```

### # Label YoY Year

_Chưa có mô tả._

- Thư mục: Label
- Dùng ở: Nhóm hàng / cardVisual

```dax
"Cùng kì: "
```

### Label first county

_Chưa có mô tả._

- Thư mục: Label
- Dùng ở: Phạm vi hiện diện / shapeMap

```dax
FIRSTNONBLANK(Counties[CountyName],1)
```

### Label first_province

_Chưa có mô tả._

- Thư mục: Label
- Dùng ở: Khu vực / shapeMap; Phạm vi hiện diện / shapeMap

```dax
FIRSTNONBLANK(Provinces[Province],1)
```

### # Label Diff YoY Count Customers

_Chưa có mô tả._

- Thư mục: Label Diff YoY
- Dùng ở: Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / cardVisual; Tổng quan / cardVisual
- Dựa trên: # Diff YoY Count Customers, # YoY Count Customers

```dax
VAR up_arrow = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target =  [# YoY Count Customers]
VAR targetdiffamount = [# Diff YoY Count Customers]
VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target,0), "0%")

RETURN
IF(
    targetdiffamount <0, targetpercent&" "&down_arrow,
    targetpercent&" "&up_arrow
)
```

### # Label Diff YoY Count Province

_Chưa có mô tả._

- Thư mục: Label Diff YoY
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff YoY Count Province, # YoY Count Province

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# YoY Count Province]
        VAR targetdiffamount = [# Diff YoY Count Province]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff YoY Sum Cost

_Chưa có mô tả._

- Thư mục: Label Diff YoY
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff YoY Sum Cost, # YoY Sum Cost

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# YoY Sum Cost]
        VAR targetdiffamount = [# Diff YoY Sum Cost]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff YoY Sum Less Deduction

_Chưa có mô tả._

- Thư mục: Label Diff YoY
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff YoY Sum Less Deduction, # YoY Sum Less Deduction

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# YoY Sum Less Deduction]
        VAR targetdiffamount = [# Diff YoY Sum Less Deduction]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff YoY Sum Net Revenue

_Chưa có mô tả._

- Thư mục: Label Diff YoY
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / cardVisual; Nhóm hàng / pivotTable; Tooltip Revenue / cardVisual; Tổng quan / cardVisual
- Dựa trên: # Diff YoY Sum Net Revenue, # YoY Sum Net Revenue

```dax
VAR up_arrow = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target =  [# YoY Sum Net Revenue]
VAR targetdiffamount = [# Diff YoY Sum Net Revenue]
VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target,0), "0%")

RETURN
IF(
    targetdiffamount <0, targetpercent&" "&down_arrow,
    targetpercent&" "&up_arrow
)
```

### # Label Diff YoY Sum Profit

_Chưa có mô tả._

- Thư mục: Label Diff YoY
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff YoY Sum Profit, # YoY Sum Profit

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# YoY Sum Profit]
        VAR targetdiffamount = [# Diff YoY Sum Profit]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff YoY Sum Rebate

_Chưa có mô tả._

- Thư mục: Label Diff YoY
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff YoY Sum Rebate, # YoY Sum Rebate

```dax
VAR up_arrow = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target =  [# YoY Sum Rebate]
VAR targetdiffamount = [# Diff YoY Sum Rebate]
VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target,0), "0%")

RETURN
IF(
    targetdiffamount <0, targetpercent&" "&down_arrow,
    targetpercent&" "&up_arrow
)
```

### # Label Diff YoY Sum Revenue

_Chưa có mô tả._

- Thư mục: Label Diff YoY
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff YoY Sum Revenue, # YoY Sum Revenue

```dax
VAR up_arrow = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target =  [# YoY Sum Revenue]
VAR targetdiffamount = [# Diff YoY Sum Revenue]
VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target,0), "0%")

RETURN
IF(
    targetdiffamount <0, targetpercent&" "&down_arrow,
    targetpercent&" "&up_arrow
)
```

## Measure

### # Average Order Value

_Chưa có mô tả._

- Dùng ở: Nhóm hàng / tableEx
- Dựa trên: # Count Order, # Sum Net Revenue

```dax
[# Sum Net Revenue] / [# Count Order]
```

### # Diff YoY Sum Net Revenue New Customer

_Chưa có mô tả._

- Dùng ở: Khách mới & rời bỏ / pivotTable
- Dựa trên: # Sum Net Revenue New Customer, # YoY Sum Net Revenue New Customer

```dax
[# Sum Net Revenue New Customer] - [# YoY Sum Net Revenue New Customer]
```

### # MaxDate

_Chưa có mô tả._

- Dùng ở: gián tiếp

```dax
MAX(Sales[Date])
```

### # YoY Sum Net Revenue New Customer

_Chưa có mô tả._

- Dùng ở: Khách mới & rời bỏ / pivotTable
- Dựa trên: # Sum Net Revenue New Customer

```dax
var _year = SELECTEDVALUE('Date'[Year])
RETURN
CALCULATE([# Sum Net Revenue New Customer], SAMEPERIODLASTYEAR('Date'[Date]))
```

### IsNewCustomer

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng

```dax
VAR _YearSelected =
    SELECTEDVALUE ( 'Date'[Year] )
VAR _YearStart =
    CALCULATE (
        YEAR ( MIN ( Sales[Date] ) ),
        ALLEXCEPT ( Sales, Sales[CustomerID] )
    )
RETURN
IF ( _YearStart = _YearSelected, 1, 0 )
```

### Zero

_Chưa có mô tả._

- Dùng ở: Tổng quan / clusteredBarChart

```dax
0
```

### min sales date

_Chưa có mô tả._

- Dùng ở: có vẻ không dùng

```dax
CALCULATE (
    MIN ( Sales[Date] ),
    ALL ( Sales )
)
```

### # Count Churned Customers

_Chưa có mô tả._

- Thư mục: Count
- Dùng ở: Khách mới & rời bỏ / cardVisual; Khách mới & rời bỏ / pivotTable

```dax
VAR _Year = SELECTEDVALUE ( 'Date'[Year] )
VAR CustomersPrevYear =
    CALCULATETABLE (
        VALUES ( Sales[CustomerID] ),
        FILTER ( ALL ( 'Date' ), 'Date'[Year] = _Year - 1 )
    )
VAR CustomersCurrYear =
    CALCULATETABLE (
        VALUES ( Sales[CustomerID] ),
        FILTER ( ALL ( 'Date' ), 'Date'[Year] = _Year )
    )
RETURN
COUNTROWS ( EXCEPT ( CustomersPrevYear, CustomersCurrYear ) )
```

### # Count New Customer

_Chưa có mô tả._

- Thư mục: Count
- Định dạng: `0`
- Dùng ở: Khách mới & rời bỏ / cardVisual; Khách mới & rời bỏ / pivotTable
- Dựa trên: # Count Customer

```dax
VAR _year =SELECTEDVALUE('Date'[Year])
RETURN
CALCULATE([# Count Customer], Customers[Year_Start] = _year)
```

### # Count New Customers (Ever-First-Time, Year)

_Chưa có mô tả._

- Thư mục: Count
- Dùng ở: có vẻ không dùng

```dax
VAR StartDate = MIN ( 'Date'[Date] )
VAR EndDate   = MAX ( 'Date'[Date] )
VAR Cust_In   =
    CALCULATETABLE (
        DISTINCT ( 'Sales'[CustomerID] ),
        ALL ( 'Date' ),
        'Date'[Date] >= StartDate,
        'Date'[Date] <= EndDate
        -- , USERELATIONSHIP( 'Date'[Date], 'Sales'[OrderDate] )
    )
VAR Cust_Before =
    CALCULATETABLE (
        DISTINCT ( 'Sales'[CustomerID] ),
        ALL ( 'Date' ),
        'Date'[Date] < StartDate
        -- , USERELATIONSHIP( 'Date'[Date], 'Sales'[OrderDate] )
    )
RETURN COUNTROWS ( EXCEPT ( Cust_In, Cust_Before ) )
```

### # Count Order

_Chưa có mô tả._

- Thư mục: Count
- Định dạng: `#,0`
- Dùng ở: Khu vực / cardVisual; Khu vực / tableEx; Khách hàng / cardVisual; Khách hàng / pieChart; Khách hàng / tableEx; Nhà máy / cardVisual; Nhà máy / tableEx; Nhóm hàng / cardVisual; Nhóm hàng / tableEx; Tổng quan / cardVisual

```dax
DISTINCTCOUNT(Sales[SaleOrderID])
```

### # Count Products

_Chưa có mô tả._

- Thư mục: Count
- Định dạng: `0`
- Dùng ở: Nhà máy / pieChart

```dax
DISTINCTCOUNT(Sales[ProductID])
```

### # Count Customer

_Chưa có mô tả._

- Thư mục: Customers
- Định dạng: `#,0`
- Dùng ở: Khu vực / cardVisual; Khu vực / tableEx; Khách hàng / cardVisual; Khách hàng / lineClusteredColumnComboChart; Nhà máy / cardVisual; Nhà máy / tableEx; Nhóm hàng / cardVisual; Phạm vi hiện diện / cardVisual; Phạm vi hiện diện / pivotTable; Tổng quan / cardVisual
- Dựa trên: # Label Have Customer

```dax
var cus_count = DISTINCTCOUNT(Sales[CustomerID])
RETURN
if(cus_count,cus_count,if([# Label Have Customer] = "Có",0,BLANK()))
```

### Sum Lost Revenue (Churned) Diff % PD

_Chưa có mô tả._

- Thư mục: Diff % PD
- Định dạng: `0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned), Sum Lost Revenue (Churned) PD

```dax
VAR this_value = [Sum Lost Revenue (Churned)]
VAR vs_value   = [Sum Lost Revenue (Churned) PD]
RETURN
DIVIDE(this_value, vs_value, 0)
```

### Sum Lost Revenue (Churned) Diff % PM

_Chưa có mô tả._

- Thư mục: Diff % PM
- Định dạng: `0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned), Sum Lost Revenue (Churned) PM

```dax
VAR this_value = [Sum Lost Revenue (Churned)]
VAR vs_value   = [Sum Lost Revenue (Churned) PM]
RETURN
DIVIDE(this_value, vs_value, 0)
```

### Sum Lost Revenue (Churned) Diff % PY

_Chưa có mô tả._

- Thư mục: Diff % PY
- Định dạng: `0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned), Sum Lost Revenue (Churned) PY

```dax
VAR this_value = [Sum Lost Revenue (Churned)]
VAR vs_value   = [Sum Lost Revenue (Churned) PY]
RETURN
DIVIDE(this_value, vs_value, 0)
```

### Sum Lost Revenue (Churned) Diff % YoY

_Chưa có mô tả._

- Thư mục: Diff % YoY
- Định dạng: `0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned), Sum Lost Revenue (Churned) YoY

```dax
VAR this_value = [Sum Lost Revenue (Churned)]
VAR vs_value   = [Sum Lost Revenue (Churned) YoY]
RETURN
DIVIDE(this_value, vs_value, 0)
```

### # Diff YoY Count Customers

_Chưa có mô tả._

- Thư mục: Diff YoY
- Định dạng: `#,0`
- Dùng ở: Nhóm hàng / cardVisual
- Dựa trên: # Count Customer, # YoY Count Customers

```dax
[# Count Customer] - [# YoY Count Customers]
```

### # Diff YoY Count Province

_Chưa có mô tả._

- Thư mục: Diff YoY
- Dùng ở: có vẻ không dùng
- Dựa trên: # Count Province, # YoY Count Province

```dax
[# Count Province] - [# YoY Count Province]
```

### # Diff YoY Sum Less Deduction

_Chưa có mô tả._

- Thư mục: Diff YoY
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Less Deduction, # YoY Sum Less Deduction

```dax
[# Sum Less Deduction] - [# YoY Sum Less Deduction]
```

### # Diff YoY Sum Net Revenue

_Chưa có mô tả._

- Thư mục: Diff YoY
- Định dạng: `#,0.00`
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khách hàng / cardVisual; Khách hàng / tableEx; Nhà máy / cardVisual; Nhà máy / tableEx; Nhóm hàng / cardVisual; Nhóm hàng / pivotTable; Tooltip Revenue / cardVisual; Tổng quan / cardVisual; Tổng quan / treemap
- Dựa trên: # Sum Net Revenue, # YoY Sum Net Revenue

```dax
[# Sum Net Revenue] - [# YoY Sum Net Revenue]
```

### # Diff YoY Sum Rebate

_Chưa có mô tả._

- Thư mục: Diff YoY
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Rebate, # YoY Sum Rebate

```dax
[# Sum Rebate] - [# YoY Sum Rebate]
```

### # Diff YoY Sum Revenue

_Chưa có mô tả._

- Thư mục: Diff YoY
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Revenue, # YoY Sum Revenue

```dax
[# Sum Revenue] - [# YoY Sum Revenue]
```

### Sum Lost Revenue (Churned) Diff PD

_Chưa có mô tả._

- Thư mục: DiffPD
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned), Sum Lost Revenue (Churned) PD

```dax
VAR this_value = [Sum Lost Revenue (Churned)]
VAR vs_value   = [Sum Lost Revenue (Churned) PD]
RETURN
IF(ISBLANK(vs_value), BLANK(), IF(ISBLANK(this_value), 0, this_value - vs_value))
```

### Sum Lost Revenue (Churned) Diff PM

_Chưa có mô tả._

- Thư mục: DiffPM
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned), Sum Lost Revenue (Churned) PM

```dax
VAR this_value = [Sum Lost Revenue (Churned)]
VAR vs_value   = [Sum Lost Revenue (Churned) PM]
RETURN
IF(ISBLANK(vs_value), BLANK(), IF(ISBLANK(this_value), 0, this_value - vs_value))
```

### Sum Lost Revenue (Churned) Diff PY

_Chưa có mô tả._

- Thư mục: DiffPY
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned), Sum Lost Revenue (Churned) PY

```dax
VAR this_value = [Sum Lost Revenue (Churned)]
VAR vs_value   = [Sum Lost Revenue (Churned) PY]
RETURN
IF(ISBLANK(vs_value), BLANK(), IF(ISBLANK(this_value), 0, this_value - vs_value))
```

### Sum Lost Revenue (Churned) Diff YoY

_Chưa có mô tả._

- Thư mục: DiffYoY
- Dùng ở: Khách mới & rời bỏ / pivotTable
- Dựa trên: Sum Lost Revenue (Churned), Sum Lost Revenue (Churned) YoY

```dax
VAR this_value = [Sum Lost Revenue (Churned)]
VAR vs_value   = [Sum Lost Revenue (Churned) YoY]
RETURN
IF(ISBLANK(vs_value), BLANK(), IF(ISBLANK(this_value), 0, this_value - vs_value))
```

### # Max Revenue - Revenue

_Chưa có mô tả._

- Thư mục: For CustomerType
- Định dạng: `#,0.00`
- Dùng ở: Khách hàng / cardVisual
- Dựa trên: # Sum Net Revenue

```dax
VAR MaxRevenue =
    MAXX(
        VALUES('Date'[Year]),
        CALCULATE([# Sum Net Revenue])
    )
VAR MaxRevenueYear =
    MAXX(
        FILTER(
            VALUES('Date'[Year]),
            CALCULATE([# Sum Net Revenue]) = MaxRevenue
        ),
        'Date'[Year]
    )
RETURN
    MaxRevenue
```

### # Max Revenue - Year Label

_Chưa có mô tả._

- Thư mục: For CustomerType
- Dùng ở: Khách hàng / cardVisual
- Dựa trên: # Sum Net Revenue

```dax
VAR MaxRevenue =
    MAXX(
        VALUES('Date'[Year]),
        CALCULATE([# Sum Net Revenue])
    )
VAR MaxRevenueYear =
    MAXX(
        FILTER(
            VALUES('Date'[Year]),
            CALCULATE([# Sum Net Revenue]) = MaxRevenue
        ),
        'Date'[Year]
    )
RETURN
    MaxRevenueYear
```

### # Count County

_Chưa có mô tả._

- Thư mục: Geography
- Dùng ở: gián tiếp

```dax
COUNT(Counties[CountyID])
```

### # Count County Have Customer

_Chưa có mô tả._

- Thư mục: Geography
- Dùng ở: gián tiếp
- Dựa trên: # Count Customer

```dax
COUNTROWS(
    FILTER(
        DISTINCT(Customers[County ID]),
        [# Count Customer] > 0
    )
)
```

### # Count Province

_Chưa có mô tả._

- Thư mục: Geography
- Dùng ở: gián tiếp

```dax
CALCULATE(DISTINCTCOUNT(Provinces[Province]), FILTER(Provinces,Provinces[CountryID]<> "khác"))
```

### # Count Province Have Customer

_Chưa có mô tả._

- Thư mục: Geography
- Dùng ở: Khu vực / card

```dax
CALCULATE(DISTINCTCOUNTNOBLANK(Provinces[ProvinceID]), FILTER(Sales,Sales[Net_Revenue] > 0), Provinces[Province] <> "khác")
```

### # Max Population

_Chưa có mô tả._

- Thư mục: Geography
- Định dạng: `0`
- Dùng ở: có vẻ không dùng

```dax
MAX(Counties[Population])
```

### # Sum Population Count

_Chưa có mô tả._

- Thư mục: Geography
- Định dạng: `#,0`
- Dùng ở: Phạm vi hiện diện / pivotTable

```dax
SUM(Counties[Population])
```

### # Suml Area

_Chưa có mô tả._

- Thư mục: Geography
- Dùng ở: gián tiếp

```dax
SUM(Counties[Area])
```

### # Suml Emirates

_Chưa có mô tả._

- Thư mục: Geography
- Định dạng: `0`
- Dùng ở: Phạm vi hiện diện / pivotTable
- Dựa trên: # Sum Population Count, # Suml Area

```dax
DIVIDE([# Sum Population Count],[# Suml Area])
```

### # Label Sum Lost Revenue (Churned) Diff % PD

_Chưa có mô tả._

- Thư mục: Label Diff %PD
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned) Diff % PD, Sum Lost Revenue (Churned) Diff PD, Sum Lost Revenue (Churned) PD

```dax
VAR up_arrow   = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target = [Sum Lost Revenue (Churned) PD]
VAR diff   = [Sum Lost Revenue (Churned) Diff PD]
VAR diff_percent = [Sum Lost Revenue (Churned) Diff % PD]
VAR pct = FORMAT(diff_percent, "#,##0%")
RETURN IF(diff < 0, pct & " " & down_arrow, pct & " " & up_arrow)
```

### # Label Sum Lost Revenue (Churned) Diff % PM

_Chưa có mô tả._

- Thư mục: Label Diff %PM
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned) Diff % PM, Sum Lost Revenue (Churned) Diff PM, Sum Lost Revenue (Churned) PM

```dax
VAR up_arrow   = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target = [Sum Lost Revenue (Churned) PM]
VAR diff   = [Sum Lost Revenue (Churned) Diff PM]
VAR diff_percent = [Sum Lost Revenue (Churned) Diff % PM]
VAR pct = FORMAT(diff_percent, "#,##0%")
RETURN IF(diff < 0, pct & " " & down_arrow, pct & " " & up_arrow)
```

### # Label Sum Lost Revenue (Churned) Diff % PY

_Chưa có mô tả._

- Thư mục: Label Diff %PY
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned) Diff % PY, Sum Lost Revenue (Churned) Diff PY, Sum Lost Revenue (Churned) PY

```dax
VAR up_arrow   = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target = [Sum Lost Revenue (Churned) PY]
VAR diff   = [Sum Lost Revenue (Churned) Diff PY]
VAR diff_percent = [Sum Lost Revenue (Churned) Diff % PY]
VAR pct = FORMAT(diff_percent, "#,##0%")
RETURN IF(diff < 0, pct & " " & down_arrow, pct & " " & up_arrow)
```

### # Label Sum Lost Revenue (Churned) Diff % YoY

_Chưa có mô tả._

- Thư mục: Label Diff %YoY
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned) Diff % YoY, Sum Lost Revenue (Churned) Diff YoY, Sum Lost Revenue (Churned) YoY

```dax
VAR up_arrow   = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target = [Sum Lost Revenue (Churned) YoY]
VAR diff   = [Sum Lost Revenue (Churned) Diff YoY]
VAR diff_percent = [Sum Lost Revenue (Churned) Diff % YoY]
VAR pct = FORMAT(diff_percent, "#,##0%")
RETURN IF(diff < 0, pct & " " & down_arrow, pct & " " & up_arrow)
```

### # Ratio Less Deduction

_Chưa có mô tả._

- Thư mục: Less Deduction
- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Less Deduction, # Sum Revenue

```dax
[# Sum Less Deduction] / [# Sum Revenue]
```

### # Ratio Sum Discount

_Chưa có mô tả._

- Thư mục: Less Deduction
- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Less Deduction

```dax
DIVIDE(SUM(Sales[Discount]),[# Sum Less Deduction])
```

### # Ratio Sum Rebate

_Chưa có mô tả._

- Thư mục: Less Deduction
- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Less Deduction

```dax
DIVIDE(SUM(Sales[Rebates]),[# Sum Less Deduction])
```

### # Ratio Sum Value Return

_Chưa có mô tả._

- Thư mục: Less Deduction
- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Less Deduction

```dax
DIVIDE(SUM(Sales[Value_Return]),[# Sum Less Deduction])
```

### # Diff Count Orders

_Chưa có mô tả._

- Thư mục: Order
- Định dạng: `#,0`
- Dùng ở: Nhóm hàng / cardVisual
- Dựa trên: # Count Order, # YoY Count Orders

```dax
[# Count Order] - [# YoY Count Orders]
```

### # Label Diff Count Orders

_Chưa có mô tả._

- Thư mục: Order
- Dùng ở: Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / cardVisual; Tổng quan / cardVisual
- Dựa trên: # Diff Count Orders, # YoY Count Orders

```dax
VAR up_arrow = UNICHAR(9650)
VAR down_arrow = UNICHAR(9660)
VAR target =  [# YoY Count Orders]
VAR targetdiffamount = [# Diff Count Orders]
VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target,0), "0%")

RETURN
IF(
    targetdiffamount <0, targetpercent&" "&down_arrow,
    targetpercent&" "&up_arrow
)
```

### # YoY Count Orders

_Chưa có mô tả._

- Thư mục: Order
- Định dạng: `#,0`
- Dùng ở: Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / cardVisual; Tổng quan / cardVisual
- Dựa trên: # Count Order, # MaxDate

```dax
var YoY_Maxdate = [# MaxDate] -365
RETURN
CALCULATE([# Count Order], SAMEPERIODLASTYEAR('Date'[Date]), 'Date'[Date] < YoY_Maxdate)
```

### Sum Lost Revenue (Churned) PD

_Chưa có mô tả._

- Thư mục: PD
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned)

```dax
CALCULATE([Sum Lost Revenue (Churned)], PREVIOUSDAY('Date'[Date]))
```

### Sum Lost Revenue (Churned) PM

_Chưa có mô tả._

- Thư mục: PM
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned)

```dax
CALCULATE([Sum Lost Revenue (Churned)], PREVIOUSMONTH('Date'[Date]))
```

### # PY Sum Discount

_Chưa có mô tả._

- Thư mục: PY
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Discount

```dax
CALCULATE([# Sum Discount], PREVIOUSYEAR('Date'[Date]))
```

### # PY Sum Less Deduction

_Chưa có mô tả._

- Thư mục: PY
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Less Deduction

```dax
CALCULATE([# Sum Less Deduction], PREVIOUSYEAR('Date'[Date]))
```

### # PY Sum Net Revenue

_Chưa có mô tả._

- Thư mục: PY
- Định dạng: `#,0.00`
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / cardVisual; Nhóm hàng / pivotTable; Tooltip Revenue / cardVisual; Tổng quan / cardVisual
- Dựa trên: # Sum Net Revenue

```dax
CALCULATE([# Sum Net Revenue], PREVIOUSYEAR('Date'[Date]))
```

### # PY Sum Rebate

_Chưa có mô tả._

- Thư mục: PY
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Rebate

```dax
CALCULATE([# Sum Rebate], PREVIOUSYEAR('Date'[Date]))
```

### # PY Sum Value Return

_Chưa có mô tả._

- Thư mục: PY
- Định dạng: `#,0.00`
- Dùng ở: Nhóm hàng / cardVisual
- Dựa trên: # Sum Value Return

```dax
CALCULATE([# Sum Value Return], PREVIOUSYEAR('Date'[Date]))
```

### Sum Lost Revenue (Churned) PY

_Chưa có mô tả._

- Thư mục: PY
- Dùng ở: có vẻ không dùng
- Dựa trên: Sum Lost Revenue (Churned)

```dax
CALCULATE([Sum Lost Revenue (Churned)], PREVIOUSYEAR('Date'[Date]))
```

### # Diff PY Sum Discount

_Chưa có mô tả._

- Thư mục: PY Diff
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # PY Sum Discount, # Sum Discount

```dax
[# Sum Discount] - [# PY Sum Discount]
```

### # Diff PY Sum Less Deduction

_Chưa có mô tả._

- Thư mục: PY Diff
- Dùng ở: có vẻ không dùng
- Dựa trên: # PY Sum Less Deduction, # Sum Less Deduction

```dax
[# Sum Less Deduction] - [# PY Sum Less Deduction]
```

### # Diff PY Sum Net Revenue

_Chưa có mô tả._

- Thư mục: PY Diff
- Định dạng: `#,0.00`
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / pivotTable; Tổng quan / cardVisual
- Dựa trên: # PY Sum Net Revenue, # Sum Net Revenue

```dax
[# Sum Net Revenue] - [# PY Sum Net Revenue]
```

### # Diff PY Sum Rebate

_Chưa có mô tả._

- Thư mục: PY Diff
- Định dạng: `0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # PY Sum Rebate, # Sum Rebate

```dax
[# Sum Rebate] - [# PY Sum Rebate]
```

### # Diff PY Sum Value Return

_Chưa có mô tả._

- Thư mục: PY Diff
- Định dạng: `#,0.00`
- Dùng ở: Nhóm hàng / cardVisual
- Dựa trên: # PY Sum Value Return, # Sum Value Return

```dax
[# Sum Value Return] - [# PY Sum Value Return]
```

### # Label Diff PY Sum Discount

_Chưa có mô tả._

- Thư mục: PY Label
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff PY Sum Discount, # PY Sum Discount

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# PY Sum Discount]
        VAR targetdiffamount = [# Diff PY Sum Discount]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "#,##0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff PY Sum Less Deduction

_Chưa có mô tả._

- Thư mục: PY Label
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff PY Sum Less Deduction, # PY Sum Less Deduction

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# PY Sum Less Deduction]
        VAR targetdiffamount = [# Diff PY Sum Less Deduction]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "#,##0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff PY Sum Net Revenue

_Chưa có mô tả._

- Thư mục: PY Label
- Định dạng: `Text`
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / cardVisual; Nhóm hàng / pivotTable; Tổng quan / cardVisual
- Dựa trên: # Diff PY Sum Net Revenue, # PY Sum Net Revenue

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# PY Sum Net Revenue]
        VAR targetdiffamount = [# Diff PY Sum Net Revenue]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "#,##0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff PY Sum Rebate

_Chưa có mô tả._

- Thư mục: PY Label
- Định dạng: `Text`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Diff PY Sum Rebate, # PY Sum Rebate

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# PY Sum Rebate]
        VAR targetdiffamount = [# Diff PY Sum Rebate]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "#,##0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Label Diff PY Sum Value Return

_Chưa có mô tả._

- Thư mục: PY Label
- Định dạng: `Text`
- Dùng ở: Nhóm hàng / cardVisual
- Dựa trên: # Diff PY Sum Value Return, # PY Sum Value Return

```dax
VAR up_arrow = UNICHAR(9650)
        VAR down_arrow = UNICHAR(9660)
        VAR target = [# PY Sum Value Return]
        VAR targetdiffamount = [# Diff PY Sum Value Return]
        VAR targetpercent = FORMAT(DIVIDE(targetdiffamount, target, 0), "#,##0%")
        RETURN
        IF(
            targetdiffamount < 0, 
            targetpercent & " " & down_arrow,
            targetpercent & " " & up_arrow
        )
```

### # Pareto Measure Rank

_Chưa có mô tả._

- Thư mục: Pareto
- Dùng ở: có vẻ không dùng
- Dựa trên: # Chosen Object

```dax
[# Chosen Object]
```

### # Max Sum Revenue

_Chưa có mô tả._

- Thư mục: Plan
- Định dạng: `0.00`
- Dùng ở: Khách hàng / lineClusteredColumnComboChart

```dax
SUM(DataPlan[Doanh thu tăng trưởng])
```

### # Min Sum Revenue

_Chưa có mô tả._

- Thư mục: Plan
- Dùng ở: có vẻ không dùng

```dax
SUM(DataPlan[Doanh thu bảo toàn])
```

### # Sum Discount

_Chưa có mô tả._

- Thư mục: Sum
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng

```dax
SUM(Sales[Discount])
```

### # Sum Less Deduction

_Chưa có mô tả._

- Thư mục: Sum
- Dùng ở: có vẻ không dùng
- Dựa trên: # Sum Discount, # Sum Rebate, # Sum Value Return

```dax
[# Sum Rebate] + [# Sum Discount] + [# Sum Value Return]
```

### # Sum Net Revenue

_Chưa có mô tả._

- Thư mục: Sum
- Định dạng: `#,0.00`
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khu vực / clusteredBarChart; Khu vực / shapeMap; Khu vực / tableEx; Khách hàng / cardVisual; Khách hàng / clusteredBarChart; Khách hàng / lineChart; Khách hàng / lineClusteredColumnComboChart; Khách hàng / tableEx; Nhà máy / barChart; Nhà máy / cardVisual; Nhà máy / clusteredBarChart; Nhà máy / lineChart; Nhà máy / pieChart; Nhà máy / tableEx; Nhóm hàng / cardVisual; Nhóm hàng / lineChart; Nhóm hàng / pivotTable; Nhóm hàng / tableEx; Nhóm hàng / treemap; Phạm vi hiện diện / cardVisual; Phạm vi hiện diện / pivotTable; Phạm vi hiện diện / shapeMap; Tooltip Revenue / cardVisual; Tổng quan / cardVisual; Tổng quan / clusteredBarChart; Tổng quan / lineChart; Tổng quan / treemap

```dax
SUM(Sales[Net_Revenue])
```

### # Sum Net Revenue New Customer

_Chưa có mô tả._

- Thư mục: Sum
- Dùng ở: Khách mới & rời bỏ / cardVisual; Khách mới & rời bỏ / pivotTable
- Dựa trên: # Sum Net Revenue

```dax
var _year = SELECTEDVALUE('Date'[Year])
RETURN
CALCULATE([# Sum Net Revenue],Customers[Year_Start] = _year)
```

### # Sum Rebate

_Chưa có mô tả._

- Thư mục: Sum
- Định dạng: `0.00`
- Dùng ở: gián tiếp

```dax
SUM(Sales[Rebates])
```

### # Sum Revenue

_Chưa có mô tả._

- Thư mục: Sum
- Định dạng: `#,0.00`
- Dùng ở: gián tiếp

```dax
SUM(Sales[TotalAmount])
```

### # Sum Value Return

_Chưa có mô tả._

- Thư mục: Sum
- Định dạng: `#,0.00`
- Dùng ở: Nhóm hàng / cardVisual; Tổng quan / cardVisual

```dax
SUM(Sales[Value_Return])
```

### Sum Lost Revenue (Churned)

_Chưa có mô tả._

- Thư mục: Sum
- Dùng ở: Khách mới & rời bỏ / cardVisual; Khách mới & rời bỏ / pivotTable
- Dựa trên: # Sum Net Revenue

```dax
VAR _Y = SELECTEDVALUE ( 'Date'[Year] )
VAR _CustomersPrevYear =
    CALCULATETABLE (
        VALUES ( Sales[CustomerID] ),
        ALL ( 'Date' ),
        'Date'[Year] = _Y - 1
    )
VAR _CustomersCurrYear =
    CALCULATETABLE (
        VALUES ( Sales[CustomerID] ),
        ALL ( 'Date' ),
        'Date'[Year] = _Y
    )
VAR _ChurnedCustomers = EXCEPT ( _CustomersPrevYear, _CustomersCurrYear )
RETURN
CALCULATE (
    [# Sum Net Revenue],                     -- tổng doanh thu của nhóm này
    ALL ( 'Date' ),                -- cố định về năm trước
    'Date'[Year] = _Y - 1,
    KEEPFILTERS ( TREATAS ( _ChurnedCustomers, Sales[CustomerID] ) )
)
```

### # YoY Count Customers

_Chưa có mô tả._

- Thư mục: YoY
- Định dạng: `#,0`
- Dùng ở: Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Nhóm hàng / cardVisual; Tổng quan / cardVisual
- Dựa trên: # Count Customer, # MaxDate

```dax
var YoY_Maxdate = [# MaxDate]
RETURN
CALCULATE([# Count Customer], 
FILTER(SAMEPERIODLASTYEAR('Date'[Date]),'Date'[Date] <  YoY_Maxdate -365))
```

### # YoY Count Province

_Chưa có mô tả._

- Thư mục: YoY
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # Count Province, # MaxDate

```dax
var YoY_Maxdate = [# MaxDate]-365
RETURN
CALCULATE([# Count Province], SAMEPERIODLASTYEAR('Date'[Date]), 'Date'[Date] < YoY_Maxdate)
```

### # YoY Sum Less Deduction

_Chưa có mô tả._

- Thư mục: YoY
- Dùng ở: có vẻ không dùng
- Dựa trên: # MaxDate, # Sum Less Deduction

```dax
var YoY_Maxdate = [# MaxDate]-365 
RETURN
CALCULATE([# Sum Less Deduction], 
    FILTER(
        SAMEPERIODLASTYEAR('Date'[Date]),
        'Date'[Date] < YoY_Maxdate 
    )
)
```

### # YoY Sum Net Revenue

_Chưa có mô tả._

- Thư mục: YoY
- Định dạng: `#,0.00`
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khu vực / clusteredBarChart; Khách hàng / cardVisual; Khách hàng / lineChart; Nhà máy / cardVisual; Nhà máy / lineChart; Nhóm hàng / cardVisual; Nhóm hàng / lineChart; Nhóm hàng / pivotTable; Tooltip Revenue / cardVisual; Tổng quan / cardVisual; Tổng quan / clusteredBarChart; Tổng quan / lineChart; Tổng quan / treemap
- Dựa trên: # MaxDate, # Sum Net Revenue

```dax
var YoY_Maxdate = [# MaxDate]-365
RETURN
CALCULATE([# Sum Net Revenue],
    SAMEPERIODLASTYEAR('Date'[Date])
)
```

### # YoY Sum Rebate

_Chưa có mô tả._

- Thư mục: YoY
- Định dạng: `#,0.00`
- Dùng ở: có vẻ không dùng
- Dựa trên: # MaxDate, # Sum Rebate

```dax
var YoY_Maxdate = [# MaxDate]-365
RETURN
CALCULATE([# Sum Rebate], 
    FILTER(
        SAMEPERIODLASTYEAR('Date'[Date]),
        'Date'[Date] < YoY_Maxdate
    ))
```

### # YoY Sum Revenue

_Chưa có mô tả._

- Thư mục: YoY
- Định dạng: `#,0.00`
- Dùng ở: Khách hàng / lineClusteredColumnComboChart
- Dựa trên: # MaxDate, # Sum Revenue

```dax
var YoY_Maxdate = [# MaxDate]-365
RETURN
CALCULATE([# Sum Revenue], 
    FILTER(
    SAMEPERIODLASTYEAR('Date'[Date]),
    'Date'[Date]<YoY_Maxdate 
)    
)
```

### Sum Lost Revenue (Churned) YoY

_Chưa có mô tả._

- Thư mục: YoY
- Dùng ở: Khách mới & rời bỏ / pivotTable
- Dựa trên: Sum Lost Revenue (Churned)

```dax
CALCULATE([Sum Lost Revenue (Churned)], SAMEPERIODLASTYEAR('Date'[Date]))
```

### % planing label

_Chưa có mô tả._

- Thư mục: planing
- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Tổng quan / cardVisual
- Dựa trên: # Sum Net Revenue, Sum Planing Net_Revenue

```dax
DIVIDE([# Sum Net Revenue],[Sum Planing Net_Revenue])
```

### Sum Net Revenue Planning vs Actual

_Chưa có mô tả._

- Thư mục: planing
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Tổng quan / cardVisual
- Dựa trên: # Sum Net Revenue, Sum Planing Net_Revenue

```dax
[# Sum Net Revenue]- [Sum Planing Net_Revenue]
```

### Sum Planing Net_Revenue

_Chưa có mô tả._

- Thư mục: planing
- Định dạng: `#,0.00`
- Dùng ở: Báo cáo / tableEx; Khu vực / cardVisual; Khách hàng / cardVisual; Nhà máy / cardVisual; Tổng quan / cardVisual

```dax
SUM(fact_planning[planinng_net_revenue])
```

## Parameter

### # Chosen Object

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng

```dax
SELECTEDVALUE('Parameter Objects'[Objects Parameter Fields])
```

### # DynamicMeasure

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # Measure Title, # Sum Net Revenue, # Sum Revenue

```dax
VAR SelectedMeas = [# Measure Title]
VAR Result =
SWITCH( SelectedMeas
    , "Doanh thu", [# Sum Revenue]
    , "Doanh thu thuần", [# Sum Net Revenue]
)
RETURN
Result
```

### # DynamicPareto

_Chưa có mô tả._

- Thư mục: Dynanamic
- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicPareto_Brand, # DynamicPareto_Customer, # DynamicPareto_ProductName, # DynamicPareto_Province

```dax
VAR SelectedDim = SELECTEDVALUE( 'Parameter Objects'[Objects Parameter Fields] )
VAR Result =
SWITCH( SelectedDim
    , "'Customers'[CustomerName]" , [# DynamicPareto_Customer]
    , "'Products'[Brand]" , [# DynamicPareto_Brand]
    , "'Products'[ProductName]" , [# DynamicPareto_ProductName]
    , "'Provinces'[Province]" , [# DynamicPareto_Province]
// ... add the other measures that can be on a pareto chart
)
RETURN
Result
```

### # DynamicPareto_Brand

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Products[Brand] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Products[Brand] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
SUMX(
    CALCULATETABLE(
        ADDCOLUMNS(
            Outer
            , "Running%"
            , DIVIDE(
                SUMX( FILTER( Inner , [InnerValue] >= [OuterValue] ) , [InnerValue] )
                , CALCULATE( [# DynamicMeasure], VALUES( Products[Brand] ) ) )
        )
    , ALL( Products[Brand] )
    )
, [Running%]
)
RETURN
Result
```

### # DynamicPareto_Customer

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Customers[CustomerName] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Customers[CustomerName] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
SUMX(
    CALCULATETABLE(
        ADDCOLUMNS(
            Outer
            , "Running%"
            , DIVIDE(
                SUMX( FILTER( Inner , [InnerValue] >= [OuterValue] ) , [InnerValue] )
                , CALCULATE( [# DynamicMeasure], VALUES( Customers[CustomerName] ) ) )
        )
    , ALL( Customers[CustomerName] )
    )
, [Running%]
)
RETURN
Result
```

### # DynamicPareto_ProductName

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Products[ProductName] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Products[ProductName] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
SUMX(
    CALCULATETABLE(
        ADDCOLUMNS(
            Outer
            , "Running%"
            , DIVIDE(
                SUMX( FILTER( Inner , [InnerValue] >= [OuterValue] ) , [InnerValue] )
                , CALCULATE( [# DynamicMeasure], VALUES( Products[ProductName] ) ) )
        )
    , ALL( Products[ProductName] )
    )
, [Running%]
)
RETURN
Result
```

### # DynamicPareto_Province

_Chưa có mô tả._

- Thư mục: Dynanamic
- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Provinces[Province] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Provinces[Province] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
SUMX(
    CALCULATETABLE(
        ADDCOLUMNS(
            Outer
            , "Running%"
            , DIVIDE(
                SUMX( FILTER( Inner , [InnerValue] >= [OuterValue] ) , [InnerValue] )
                , CALCULATE( [# DynamicMeasure], VALUES( Provinces[Province] ) ) )
        )
    , ALL( Provinces[Province] )
    )
, [Running%]
)
RETURN
Result
```

### # DynamicPercent

_Chưa có mô tả._

- Thư mục: Dynanamic
- Định dạng: `0.00%;-0.00%;0.00%`
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicPercent_Brand, # DynamicPercent_Customer, # DynamicPercent_ProductName, # DynamicPercent_Province

```dax
VAR SelectedDim = SELECTEDVALUE( 'Parameter Objects'[Objects Parameter Fields] )
VAR Result =
SWITCH( SelectedDim
    , "'Customers'[CustomerName]" , [# DynamicPercent_Customer]
    , "'Products'[Brand]" , [# DynamicPercent_Brand]
    , "'Products'[ProductName]" , [# DynamicPercent_ProductName]
    , "'Provinces'[Province]" , [# DynamicPercent_Province]
// ... add the other measures that can be on a pareto chart
)
RETURN
Result
```

### # DynamicPercent_Brand

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Products[ProductName] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Products[ProductName] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
DIVIDE([# DynamicMeasure],CALCULATE(
    [# DynamicMeasure],
    ALLSELECTED(Products[Brand])
))
RETURN
Result
```

### # DynamicPercent_Customer

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Products[ProductName] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Products[ProductName] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
DIVIDE([# DynamicMeasure],CALCULATE(
    [# DynamicMeasure],
    ALLSELECTED(Customers[CustomerName])
))
RETURN
Result
```

### # DynamicPercent_ProductName

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Products[ProductName] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Products[ProductName] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
DIVIDE([# DynamicMeasure],CALCULATE(
    [# DynamicMeasure],
    ALLSELECTED(Products[ProductName])
))
RETURN
Result
```

### # DynamicPercent_Province

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Products[ProductName] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Products[ProductName] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
DIVIDE([# DynamicMeasure],CALCULATE(
    [# DynamicMeasure],
    ALLSELECTED(Provinces[Province])
))
RETURN
Result
```

### # DynamicRank

_Chưa có mô tả._

- Thư mục: Dynanamic
- Định dạng: `0`
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicRank_Brand, # DynamicRank_Customer, # DynamicRank_ProductName, # DynamicRank_Province

```dax
VAR SelectedDim = SELECTEDVALUE( 'Parameter Objects'[Objects Parameter Fields] )
VAR Result =
SWITCH( SelectedDim
    , "'Customers'[CustomerName]" , [# DynamicRank_Customer]
    , "'Products'[Brand]" , [# DynamicRank_Brand]
    , "'Products'[ProductName]" , [# DynamicRank_ProductName]
    , "'Provinces'[Province]" , [# DynamicRank_Province]
// ... add the other measures that can be on a pareto chart
)
RETURN
Result
```

### # DynamicRank_Brand

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Result =
IF(
ISINSCOPE(Products[Brand]),
RANKX(
ALLSELECTED(Products[Brand]),
[# DynamicMeasure]))
RETURN
Result
```

### # DynamicRank_Customer

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Outer = ADDCOLUMNS( VALUES( Customers[CustomerName] ), "OuterValue" , [# DynamicMeasure] )
VAR Inner = ADDCOLUMNS( ALL( Customers[CustomerName] ), "InnerValue" , [# DynamicMeasure] )
VAR Result =
IF(
ISINSCOPE(Customers[CustomerName]),
RANKX(
ALLSELECTED(Customers[CustomerName]),
[# DynamicMeasure]))
RETURN
Result
```

### # DynamicRank_ProductName

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Result =
IF(
ISINSCOPE(Products[ProductName]),
RANKX(
ALLSELECTED(Products[ProductName]),
[# DynamicMeasure]))
RETURN
Result
```

### # DynamicRank_Province

_Chưa có mô tả._

- Thư mục: Dynanamic
- Dùng ở: có vẻ không dùng
- Dựa trên: # DynamicMeasure

```dax
VAR Result =
IF(
ISINSCOPE(Provinces[Province]),
RANKX(
ALLSELECTED(Provinces[Province]),
[# DynamicMeasure]))
RETURN
Result
```

### # Measure Title

_Chưa có mô tả._

- Thư mục: Revenue
- Dùng ở: có vẻ không dùng

```dax
SELECTEDVALUE('Parameter Measure'[Chosen Name])
```
