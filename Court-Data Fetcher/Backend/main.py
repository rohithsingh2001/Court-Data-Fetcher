from flask import Flask, jsonify, request, render_template
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select
from selenium.webdriver.chrome.options import Options
from flask_cors import CORS
import time
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime



app = Flask(__name__)
CORS(app)  
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///search_logs.db'  
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)


URL = "https://delhihighcourt.nic.in/app/get-case-type-status"

class SearchLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_type = db.Column(db.String(20))
    case_number = db.Column(db.String(20))
    case_year = db.Column(db.String(10))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    result_count = db.Column(db.Integer)
    status = db.Column(db.String(50))
    ip = db.Column(db.String(50))

    def __repr__(self):
        return f"<SearchLog {self.case_type} {self.case_number}/{self.case_year}>"


def get_driver(headless=True):
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(options=options)

@app.route('/get-case-types', methods=['GET'])
def get_case_types():
    driver = get_driver()
    try:
        driver.get(URL)
        time.sleep(2)
        select = Select(driver.find_element(By.ID, "case_type"))
        types = [opt.get_attribute("value") for opt in select.options if opt.get_attribute("value")]
        return jsonify(types)
    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        driver.quit()

@app.route('/get-case-years', methods=['GET'])
def get_case_years():
    driver = get_driver()
    try:
        driver.get(URL)
        time.sleep(2)
        select = Select(driver.find_element(By.ID, "case_year"))
        years = [opt.get_attribute("value") for opt in select.options if opt.get_attribute("value")]
        return jsonify(years)
    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        driver.quit()



@app.route('/logs', methods=['GET'])
def view_logs():
    logs = SearchLog.query.order_by(SearchLog.timestamp.desc()).all()
    return jsonify([{
        "id": log.id,
        "case_type": log.case_type,
        "case_number": log.case_number,
        "case_year": log.case_year,
        "timestamp": log.timestamp.isoformat(),
        "result_count": log.result_count,
        "status": log.status,
        "ip": log.ip
    } for log in logs])



@app.route('/submit-case', methods=['POST'])
def submit_case():
    data = request.json
    case_type = data.get("case_type")
    case_number = data.get("case_number")
    case_year = data.get("case_year")

    if not all([case_type, case_number, case_year]):
        return jsonify({"error": "Missing case_type, case_number or case_year"}), 400

    driver = get_driver()
    try:
        driver.get(URL)
        time.sleep(2)

        # Fill form
        Select(driver.find_element(By.ID, "case_type")).select_by_value(case_type)
        driver.find_element(By.ID, "case_number").send_keys(str(case_number))
        Select(driver.find_element(By.ID, "case_year")).select_by_value(case_year)

        captcha_code = driver.find_element(By.ID, "captcha-code").text.strip()
        driver.find_element(By.ID, "captchaInput").send_keys(captcha_code)
        driver.find_element(By.ID, "search").click()
        time.sleep(5)

        result = {
            "case_type": case_type,
            "case_number": case_number,
            "year": case_year,
            "captcha": captcha_code,
            "entries": []
        }

        table = driver.find_element(By.ID, "caseTable")
        rows = table.find_elements(By.TAG_NAME, "tr")

        if len(rows) > 1:
            for row in rows[1:]:
                cols = row.find_elements(By.TAG_NAME, "td")
                if len(cols) >= 4:
                    # Extract "Orders" PDF link from second <td>
                    try:
                        links = cols[1].find_elements(By.TAG_NAME, "a")
                        order_link = ""
                        for link in links:
                            if "Orders" in link.text:
                                order_link = link.get_attribute("href")
                                break
                    except:
                        order_link = ""

                    result["entries"].append({
                        "s_no": cols[0].text.strip(),
                        "case_info": cols[1].text.strip(),
                        "parties": cols[2].text.strip(),
                        "listing_info": cols[3].text.strip(),
                        "pdf_link": order_link or "No link found"
                    })

        else:
            result["message"] = "No data available"

        entry_count = len(result.get("entries", []))
        status = "Success" if entry_count > 0 else "No Data"
        ip = request.remote_addr or "Unknown"

        log = SearchLog(
            case_type=case_type,
            case_number=case_number,
            case_year=case_year,
            result_count=entry_count,
            status=status,
            ip=ip
        )
        db.session.add(log)
        db.session.commit()

        return jsonify(result)

    except Exception as e:
        return jsonify({"error": str(e)})
    finally:
        driver.quit()


if __name__ == '__main__':
    with app.app_context():
        db.create_all()  
    app.run(debug=True)

