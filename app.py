from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'medipredict-secret-key-2024'

# ─── DATABASE CONFIG ───────────────────────────────────────────────
# Replace 'YourPasswordHere' with your actual MySQL root password
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:viraj1210@localhost:3306/medipredict'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

CORS(app, origins=["*"])
db = SQLAlchemy(app)


# ─── MODELS ────────────────────────────────────────────────────────

class User(db.Model):
    __tablename__ = 'users'
    id            = db.Column(db.Integer, primary_key=True)
    name          = db.Column(db.String(100), nullable=False)
    email         = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role          = db.Column(db.String(50), default='Pharmacist')
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)


class Medicine(db.Model):
    __tablename__ = 'medicines'
    id            = db.Column(db.Integer, primary_key=True)
    user_id       = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name          = db.Column(db.String(150), nullable=False)
    category      = db.Column(db.String(100), default='Other')
    stock         = db.Column(db.Integer, default=0)
    reorder       = db.Column(db.Integer, default=50)
    monthly_sales = db.Column(db.Integer, default=0)
    days_left     = db.Column(db.Integer, default=0)
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at    = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ─── HELPERS ───────────────────────────────────────────────────────

def get_user_from_header():
    uid = request.headers.get('X-User-Id')
    if not uid:
        return None
    return User.query.get(int(uid))


# ─── AUTH ROUTES ───────────────────────────────────────────────────

@app.route('/api/register', methods=['POST'])
def register():
    data     = request.get_json()
    name     = data.get('name', '').strip()
    email    = data.get('email', '').strip().lower()
    password = data.get('password', '')

    if not name or not email or not password:
        return jsonify({'error': 'All fields are required'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'Email already registered'}), 409

    user = User(
        name=name,
        email=email,
        password_hash=generate_password_hash(password)
    )
    db.session.add(user)
    db.session.commit()

    return jsonify({
        'message': 'Registered successfully',
        'user': {'id': user.id, 'name': user.name, 'email': user.email, 'role': user.role}
    }), 201


@app.route('/api/login', methods=['POST'])
def login():
    data     = request.get_json()
    email    = data.get('email', '').strip().lower()
    password = data.get('password', '')

    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({'error': 'Invalid email or password'}), 401

    return jsonify({
        'message': 'Login successful',
        'user': {'id': user.id, 'name': user.name, 'email': user.email, 'role': user.role}
    })


@app.route('/api/logout', methods=['POST'])
def logout():
    return jsonify({'message': 'Logged out'})


# ─── MEDICINE ROUTES ───────────────────────────────────────────────

@app.route('/api/medicines', methods=['GET'])
def get_medicines():
    user = get_user_from_header()
    if not user:
        return jsonify({'error': 'Not logged in'}), 401

    medicines = Medicine.query.filter_by(user_id=user.id).all()
    return jsonify([{
        'id': m.id, 'name': m.name, 'cat': m.category,
        'stock': m.stock, 'reorder': m.reorder,
        'sales': m.monthly_sales, 'days': m.days_left
    } for m in medicines])


@app.route('/api/medicines', methods=['POST'])
def add_medicine():
    user = get_user_from_header()
    if not user:
        return jsonify({'error': 'Not logged in'}), 401

    data   = request.get_json()
    name   = data.get('name', '').strip()
    if not name:
        return jsonify({'error': 'Medicine name is required'}), 400

    stock  = int(data.get('stock', 0))
    sales  = int(data.get('sales', 0))
    reorder= int(data.get('reorder', 50))
    days   = round(stock / max(1, sales / 30)) if sales > 0 else 0

    med = Medicine(
        user_id=user.id,
        name=name,
        category=data.get('cat', 'Other'),
        stock=stock,
        reorder=reorder,
        monthly_sales=sales,
        days_left=days
    )
    db.session.add(med)
    db.session.commit()
    return jsonify({'message': 'Medicine added', 'id': med.id}), 201


@app.route('/api/medicines/<int:med_id>', methods=['PUT'])
def update_medicine(med_id):
    user = get_user_from_header()
    if not user:
        return jsonify({'error': 'Not logged in'}), 401

    med = Medicine.query.filter_by(id=med_id, user_id=user.id).first()
    if not med:
        return jsonify({'error': 'Not found'}), 404

    data = request.get_json()
    med.name          = data.get('name', med.name)
    med.category      = data.get('cat', med.category)
    med.stock         = int(data.get('stock', med.stock))
    med.reorder       = int(data.get('reorder', med.reorder))
    med.monthly_sales = int(data.get('sales', med.monthly_sales))
    med.days_left     = round(med.stock / max(1, med.monthly_sales / 30))
    db.session.commit()
    return jsonify({'message': 'Medicine updated'})


@app.route('/api/medicines/<int:med_id>', methods=['DELETE'])
def delete_medicine(med_id):
    user = get_user_from_header()
    if not user:
        return jsonify({'error': 'Not logged in'}), 401

    med = Medicine.query.filter_by(id=med_id, user_id=user.id).first()
    if not med:
        return jsonify({'error': 'Not found'}), 404

    db.session.delete(med)
    db.session.commit()
    return jsonify({'message': 'Medicine deleted'})


# ─── STATS ROUTE ───────────────────────────────────────────────────

@app.route('/api/stats', methods=['GET'])
def get_stats():
    user = get_user_from_header()
    if not user:
        return jsonify({'error': 'Not logged in'}), 401

    total    = Medicine.query.filter_by(user_id=user.id).count()
    low      = Medicine.query.filter(Medicine.user_id==user.id, Medicine.stock < Medicine.reorder).count()
    critical = Medicine.query.filter(Medicine.user_id==user.id, Medicine.stock < Medicine.reorder * 0.5).count()
    return jsonify({'total': total, 'low_stock': low, 'critical': critical})


# ─── SERVE FRONTEND ────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('medipredict-v2.html')


# ─── INIT ──────────────────────────────────────────────────────────

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        print("✅ Database tables created!")
    app.run(debug=True, port=5000)
