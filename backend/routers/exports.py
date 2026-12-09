from io import BytesIO
from fastapi import APIRouter, Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from backend.db import get_db, TRANSACTION_SELECT


router = APIRouter(
    prefix="/api/export",
    tags=["Exports"]
)

# Export transactions to Excel                              
                                                            
                                                            
@router.get("/excel")                               
def export_excel():                                         
                                                            
                                                            
    with get_db() as connection:                            
                                                            
                                                            
        transactions = connection.execute(                  
            TRANSACTION_SELECT + """                        
                ORDER BY t.transaction_date DESC            
            """                                             
        ).fetchall()                                        
                                                            
                                                            
    workbook = Workbook()                                   
                                                            
                                                            
    sheet = workbook.active                                 
    sheet.title = "Transactions"                            
                                                            
                                                            
    sheet.append([                                          
        "Transaction ID",                                   
        "Description",                                      
        "Category",                                         
        "Type",                                             
        "Amount (CAD)",                                     
        "Date"                                              
    ])                                                      
                                                            
                                                            
    # Style column headers                                  
                                                            
                                                            
    for cell in sheet[1]:                                   
                                                            
                                                            
        cell.font = Font(                                   
            bold=True,                                      
            color="FFFFFF"                                  
        )                                                   
                                                            
                                                            
        cell.fill = PatternFill(                            
            fill_type="solid",                              
            fgColor="191830"                                
        )                                                   
                                                            
                                                            
    # Add transaction records                               
                                                            
                                                            
    for transaction in transactions:                        
                                                            
                                                            
        amount = transaction["amount_cents"] / 100          
                                                            
                                                            
        if transaction["type"] == "expense":                
            amount = -amount                                
                                                            
                                                            
        sheet.append([                                      
            transaction["transaction_id"],                  
            transaction["description"],                     
            transaction["category"],                        
            transaction["type"],                            
            amount,                                         
            transaction["transaction_date"]                 
        ])                                                  
                                                            
                                                            
        # Store text safely, not as Excel formulas          
                                                            
                                                            
        for column in (2, 3, 4, 6):                         
            sheet.cell(sheet.max_row, column).data_type = "s"
                                                            
                                                            
        cell = sheet.cell(sheet.max_row, 5)                 
                                                            
                                                            
        cell.number_format = '"$"#,##0.00;-"$"#,##0.00'     
                                                            
                                                            
        cell.font = Font(                                   
            color="B74444" if amount < 0 else "32824F"      
        )                                                   
                                                            
                                                            
    # Adjust column widths                                  
                                                            
                                                            
    widths = {                                              
        "A": 18,                                            
        "B": 35,                                            
        "C": 22,                                            
        "D": 15,                                            
        "E": 20,                                            
        "F": 18                                             
    }                                                       
                                                            
                                                            
    for column, width in widths.items():                    
        sheet.column_dimensions[column].width = width       
                                                            
                                                            
    sheet.freeze_panes = "A2"                               
    sheet.auto_filter.ref = sheet.dimensions                
                                                            
                                                            
    # Generate Excel file in memory                         
                                                            
                                                            
    output = BytesIO()                                      
                                                            
                                                            
    workbook.save(output)                                   
                                                            
                                                            
    return Response(                                        
        content=output.getvalue(),                          
        media_type=(                                        
            "application/vnd.openxmlformats-"               
            "officedocument.spreadsheetml.sheet"            
        ),                                                  
        headers={                                           
            "Content-Disposition":                          
                'attachment; filename="FinTrack.xlsx"'      
        }                                                   
    )                                                       
                                                            
                                                            