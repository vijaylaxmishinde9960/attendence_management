from flask import Flask, request, jsonify, render_template
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager, jwt_required, create_access_token, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import os

app = Flask(__name__)

# Configuration
app.config['SECRET_KEY'] = 'your-secret-key-change-this'
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:viju%4021@127.0.0.1:3306/attendance_system'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = 'jwt-secret-string-change-this'
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=24)

# Initialize extensions
db = SQLAlchemy(app)
jwt = JWTManager(app)

# JWT identity loader
@jwt.user_identity_loader
def user_identity_lookup(admin_id):
    return admin_id

@jwt.user_lookup_loader
def user_lookup_callback(_jwt_header, jwt_data):
    identity = jwt_data["sub"]
    return Admin.query.filter_by(id=int(identity)).one_or_none()

# Database Models
class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(10), nullable=False)  # 'present' or 'absent'
    marked_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    employee = db.relationship('Employee', backref=db.backref('attendance_records', lazy=True))

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/admin/login', methods=['POST'])
def admin_login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    admin = Admin.query.filter_by(username=username).first()
    
    if admin and check_password_hash(admin.password_hash, password):
        access_token = create_access_token(identity=str(admin.id))
        return jsonify({
            'access_token': access_token,
            'message': 'Login successful'
        }), 200
    else:
        return jsonify({'message': 'Invalid credentials'}), 401

@app.route('/admin/employees', methods=['GET'])
@jwt_required()
def get_employees():
    employees = Employee.query.all()
    return jsonify([{
        'id': emp.id,
        'name': emp.name,
        'email': emp.email,
        'created_at': emp.created_at.isoformat()
    } for emp in employees])

@app.route('/admin/employees', methods=['POST'])
@jwt_required()
def add_employee():
    data = request.get_json()
    name = data.get('name')
    email = data.get('email')
    
    if not name or not email:
        return jsonify({'message': 'Name and email are required'}), 400
    
    # Check if employee already exists
    existing_employee = Employee.query.filter_by(email=email).first()
    if existing_employee:
        return jsonify({'message': 'Employee with this email already exists'}), 400
    
    employee = Employee(name=name, email=email)
    db.session.add(employee)
    db.session.commit()
    
    return jsonify({
        'id': employee.id,
        'name': employee.name,
        'email': employee.email,
        'message': 'Employee added successfully'
    }), 201

@app.route('/admin/employees/<int:employee_id>', methods=['PUT'])
@jwt_required()
def update_employee(employee_id):
    employee = Employee.query.get_or_404(employee_id)
    data = request.get_json()
    
    employee.name = data.get('name', employee.name)
    employee.email = data.get('email', employee.email)
    
    db.session.commit()
    
    return jsonify({
        'id': employee.id,
        'name': employee.name,
        'email': employee.email,
        'message': 'Employee updated successfully'
    })

@app.route('/admin/employees/<int:employee_id>', methods=['DELETE'])
@jwt_required()
def delete_employee(employee_id):
    employee = Employee.query.get_or_404(employee_id)
    db.session.delete(employee)
    db.session.commit()
    
    return jsonify({'message': 'Employee deleted successfully'})

@app.route('/admin/attendance', methods=['POST'])
@jwt_required()
def mark_attendance():
    data = request.get_json()
    employee_id = data.get('employee_id')
    status = data.get('status')
    date = data.get('date', datetime.now().date())
    
    if not employee_id or not status:
        return jsonify({'message': 'Employee ID and status are required'}), 400
    
    if status not in ['present', 'absent']:
        return jsonify({'message': 'Status must be present or absent'}), 400
    
    # Check if attendance already marked for this employee on this date
    existing_attendance = Attendance.query.filter_by(
        employee_id=employee_id, 
        date=date
    ).first()
    
    if existing_attendance:
        existing_attendance.status = status
        existing_attendance.marked_at = datetime.utcnow()
    else:
        attendance = Attendance(
            employee_id=employee_id,
            date=date,
            status=status
        )
        db.session.add(attendance)
    
    db.session.commit()
    
    return jsonify({'message': 'Attendance marked successfully'})

@app.route('/admin/attendance/report', methods=['GET'])
@jwt_required()
def get_attendance_report():
    date = request.args.get('date', datetime.now().date())
    
    # Get all employees
    employees = Employee.query.all()
    
    # Get attendance for the specified date
    attendance_records = Attendance.query.filter_by(date=date).all()
    
    # Create a dictionary for quick lookup
    attendance_dict = {record.employee_id: record.status for record in attendance_records}
    
    # Prepare report data
    report_data = []
    present_count = 0
    absent_count = 0
    
    for employee in employees:
        status = attendance_dict.get(employee.id, 'not_marked')
        if status == 'present':
            present_count += 1
        elif status == 'absent':
            absent_count += 1
            
        report_data.append({
            'id': employee.id,
            'name': employee.name,
            'email': employee.email,
            'status': status
        })
    
    return jsonify({
        'date': date.isoformat() if hasattr(date, 'isoformat') else str(date),
        'total_employees': len(employees),
        'present_count': present_count,
        'absent_count': absent_count,
        'not_marked_count': len(employees) - present_count - absent_count,
        'employees': report_data
    })

@app.route('/admin/attendance/bulk', methods=['POST'])
@jwt_required()
def bulk_mark_attendance():
    data = request.get_json()
    attendance_data = data.get('attendance_data', [])
    date = data.get('date', datetime.now().date())
    
    if not attendance_data:
        return jsonify({'message': 'Attendance data is required'}), 400
    
    # Clear existing attendance for this date
    Attendance.query.filter_by(date=date).delete()
    
    # Add new attendance records
    for record in attendance_data:
        attendance = Attendance(
            employee_id=record['employee_id'],
            date=date,
            status=record['status']
        )
        db.session.add(attendance)
    
    db.session.commit()
    
    return jsonify({'message': 'Bulk attendance marked successfully'})

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # Create default admin if not exists
        admin = Admin.query.filter_by(username='admin').first()
        if not admin:
            admin = Admin(
                username='admin',
                password_hash=generate_password_hash('admin123')
            )
            db.session.add(admin)
            db.session.commit()
            print("Default admin created - Username: admin, Password: admin123")
    
    app.run(debug=True, host='0.0.0.0', port=5000)
