from flask import Flask, request, jsonify, render_template, session, redirect, url_for, flash
from pymongo import MongoClient, errors
from werkzeug.utils import secure_filename
from bson.objectid import ObjectId
import bcrypt
import os
import random
import datetime
import requests

app = Flask(__name__)
app.secret_key = 'dev_secret_key_fixed' # Fixed key to keep you logged in during server restarts

UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Route for Photographer Logout
@app.route('/logout')
def logout():
    session.clear()  # Clears the user session
    return redirect(url_for('home'))  # Redirects to the homepage (ensure 'index' matches your view function name)

# Route for Admin Logout
@app.route('/admin/logout')
def admin_logout():
    session.clear()  # Clears the admin session
    return redirect(url_for('home'))  # Redirects to homepage


# MongoDB Connection
# Ensure your MongoDB service is running on the default port
try:
    client = MongoClient('mongodb://localhost:27017/', serverSelectionTimeoutMS=5000)
    client.server_info()  # will raise an exception if connection fails
    db = client['photomind']
    photographers_collection = db['photographers']
    admins_collection = db['admins']
    shoot_types_collection = db['shoot_types']
    poses_collection = db['poses']
    lighting_rules_collection = db['lighting_rules']
    ai_suggestions_collection = db['ai_suggestions']
    history_collection = db['user_history']
    chat_logs_collection = db['chat_logs']
    print("MongoDB connected successfully.")
except errors.ConnectionFailure as e:
    print(f"Could not connect to MongoDB: {e}")
    # Depending on your application's needs, you might want to exit or handle this differently.
    # For this example, we'll print the error and continue, though endpoints will fail.
    client = None
    photographers_collection = None
    admins_collection = None
    poses_collection = None
    lighting_rules_collection = None
    history_collection = None
    chat_logs_collection = None

@app.route('/')
def home():
    is_logged_in = 'user_id' in session or 'admin_logged_in' in session
    shoot_types = list(shoot_types_collection.find()) if shoot_types_collection is not None else []
    return render_template('index.html', is_logged_in=is_logged_in, shoot_types=shoot_types)

@app.route('/dashboard.html')
def dashboard():
    # Ensure only logged-in users (photographers or admins) can access the dashboard
    if 'user_id' not in session and 'admin_logged_in' not in session:
        return redirect(url_for('home'))
    
    is_admin = 'admin_logged_in' in session
    shoot_types = list(shoot_types_collection.find()) if shoot_types_collection is not None else []
    return render_template('dashboard.html', is_admin=is_admin, shoot_types=shoot_types)

def get_shoot_data_internal(shoot_type, location_filter=None, lighting_filter=None):
    """Helper to fetch poses and rules for a specific shoot type."""
    poses = []
    rules = []
    
    if client is None:
        return poses, rules

    # Build query filters for the recommendation engine
    pose_query = {"category": "pose"}
    if location_filter:
        pose_query["location"] = location_filter
    if lighting_filter:
        pose_query["lighting"] = lighting_filter

    # 1. Check if a specific collection exists for this shoot type (New Architecture)
    if shoot_type in db.list_collection_names():
        specific_col = db[shoot_type]
        
        for p in specific_col.find(pose_query):
            p['_id'] = str(p['_id'])
            poses.append(p)
        for r in specific_col.find({"category": "rule"}):
            r['_id'] = str(r['_id'])
            rules.append(r)
    
    # 2. Fallback/Merge with global collections (Old Architecture)
    if poses_collection is not None:
        global_query = {'shoot_type': shoot_type}
        # Merge filters if your global collection supports them
        # global_query.update(pose_query) 
        
        for p in poses_collection.find(global_query):
            p['_id'] = str(p['_id'])
            poses.append(p)

    if lighting_rules_collection is not None:
        for r in lighting_rules_collection.find({'shoot_type': shoot_type}):
            r['_id'] = str(r['_id'])
            rules.append(r)
            
    return poses, rules

@app.route('/workspace.html')
def workspace():
    # Ensure only logged-in users (photographers or admins) can access the workspace
    if 'user_id' not in session and 'admin_logged_in' not in session:
        return redirect(url_for('home'))
    
    # Support for Jinja2: Fetch data if 'type' is in query params
    shoot_type = request.args.get('type')
    poses = []
    rules = []
    
    # Recommendation Engine: Analyze parameters
    # (In a real scenario, these could come from a form submission on the dashboard)
    location_param = request.args.get('location')
    lighting_param = request.args.get('lighting')

    if shoot_type:
        poses, rules = get_shoot_data_internal(shoot_type, location_param, lighting_param)
        
        # Log Session History for Personalization
        if 'user_id' in session and history_collection is not None:
            history_collection.insert_one({
                'user_id': session['user_id'],
                'action': 'view_workspace',
                'shoot_type': shoot_type,
                'params': {'location': location_param, 'lighting': lighting_param},
                'timestamp': datetime.datetime.now()
            })

    return render_template('workspace.html', shoot_type=shoot_type, poses=poses, rules=rules)

@app.route('/api/workspace-data', methods=['GET'])
def get_workspace_data():
    # Ensure only logged-in users can access this data
    if 'user_id' not in session and 'admin_logged_in' not in session:
        return jsonify({'error': 'Unauthorized'}), 401

    shoot_type = request.args.get('type')
    if not shoot_type:
        return jsonify({'error': 'Missing shoot type'}), 400
    
    location = request.args.get('location')
    lighting = request.args.get('lighting')
    
    poses, rules = get_shoot_data_internal(shoot_type, location, lighting)
    return jsonify({'poses': poses, 'rules': rules})

# --- Chatbot Module (NLP-based Keyword Matching) ---
@app.route('/api/chat', methods=['POST'])
def chatbot():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'response': "I didn't understand that."}), 400

        user_message = data.get('message', '')
        print(f"Chatbot received: {user_message}") # Debug print
        response = ""

        # --- Grok AI Integration ---
        # Ensure you set the environment variable GROK_API_KEY
        grok_api_key = os.environ.get('GROK_API_KEY')
        
        if grok_api_key:
            try:
                # Build context from database
                system_prompt = "You are PhotoMind AI, an expert photography assistant. Provide concise, helpful advice on poses, lighting, and settings."
                if shoot_types_collection:
                    types = [t.get('name') for t in shoot_types_collection.find()]
                    if types:
                        system_prompt += f" The system supports these shoot types: {', '.join(types)}."

                payload = {
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message}
                    ],
                    "model": "grok-beta",
                    "stream": False,
                    "temperature": 0.7
                }
                headers = {"Content-Type": "application/json", "Authorization": f"Bearer {grok_api_key}"}
                
                api_res = requests.post("https://api.x.ai/v1/chat/completions", headers=headers, json=payload)
                if api_res.status_code == 200:
                    response = api_res.json()['choices'][0]['message']['content']
            except Exception as e:
                print(f"Grok API Error: {e}")

        # Fallback to local keyword matching if Grok is not configured or fails
        if not response:
            user_message = user_message.lower()

        # 1. Search for Shoot Type context in the message (Dynamic DB Search)
        found_shoot_type = None
        if shoot_types_collection:
            all_types = list(shoot_types_collection.find())
            for st in all_types:
                if st.get('name', '').lower() in user_message:
                    found_shoot_type = st.get('name')
                    break
        
        if found_shoot_type:
            # Fetch a rule for this specific shoot type from the database
            if lighting_rules_collection:
                rules_cursor = list(lighting_rules_collection.find({'shoot_type': found_shoot_type}))
                if rules_cursor:
                    selected_rule = random.choice(rules_cursor)
                    response = f"Tip for {found_shoot_type}: {selected_rule.get('rule')}"
                else:
                    response = f"I see you're interested in {found_shoot_type} photography. I don't have specific rules for that yet, but try keeping your lighting soft!"
        
        # 2. General Keyword Matching (Fallback)
        if not response:
            if 'lighting' in user_message or 'light' in user_message:
                response = "For lighting, consider the 'Golden Hour' (just after sunrise or before sunset) for soft, warm light. Indoors, try using window light or a softbox."
            elif 'pose' in user_message or 'posing' in user_message:
                response = "For posing, try to create triangles with the limbs to add interest. Ensure the subject's posture is straight but relaxed."
            elif 'camera' in user_message or 'iso' in user_message or 'shutter' in user_message:
                response = "General settings: Keep ISO low (100-400) for outdoors. Use a wide aperture (f/1.8 - f/2.8) for portraits to blur the background."
            elif 'outdoor' in user_message:
                response = "For outdoor shoots, watch out for harsh shadows at noon. Look for open shade under trees or buildings."

        # 3. Final Fallback: Give a random tip from the database
        if not response and lighting_rules_collection:
            pipeline = [{"$sample": {"size": 1}}]
            try:
                random_rule_agg = list(lighting_rules_collection.aggregate(pipeline))
                if random_rule_agg:
                    rule = random_rule_agg[0]
                    response = f"Here is a general photography tip ({rule.get('shoot_type')}): {rule.get('rule')}"
            except Exception as e:
                print(f"Aggregation error: {e}")
                response = "I'm here to help with photography! Ask me about lighting, poses, or camera settings."

        if not response:
            response = "I'm here to help with photography! Ask me about lighting, poses, or camera settings."

        # Store interaction for future reference/personalization
        if chat_logs_collection is not None:
            log_entry = {
                'user_id': session.get('user_id') or session.get('admin_logged_in'),
                'message': user_message,
                'response': response,
                'timestamp': datetime.datetime.now()
            }
            chat_logs_collection.insert_one(log_entry)

        return jsonify({'response': response})
    except Exception as e:
        print(f"Chatbot Error: {e}")
        return jsonify({'response': "Sorry, I'm having trouble connecting to my brain right now."}), 500

@app.route('/admin/dashboard')
def admin_dashboard():
    if 'admin_logged_in' in session:
        return render_template('admin_dashboard.html')
    # If not logged in, redirect to home (where the login modal is)
    return redirect(url_for('home'))

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    # Redirect to home as login is now unified in the main modal
    return redirect(url_for('home'))

@app.route('/api/register', methods=['POST'])
def register():
    try:
        data = request.get_json()
        print(f"Registering user: {data}") # Debug print
        
        name = data.get('name')
        email = data.get('email')
        password = data.get('password')
        role = data.get('role', 'photographer')

        if not name or not email or not password:
            return jsonify({'error': 'Missing fields'}), 400

        # Check if photographer already exists
        if photographers_collection.find_one({'email': email}):
            return jsonify({'error': 'Email already exists'}), 400

        # Hash the password securely
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

        # Save user to MongoDB
        photographers_collection.insert_one({
            'name': name,
            'email': email,
            'password': hashed_password, # Stored as binary hash
            'role': role
        })

        return jsonify({'message': 'User registered successfully'}), 201
    except errors.PyMongoError as e:
        print(f"Database error: {e}")
        return jsonify({'error': 'Database connection failed. Please ensure MongoDB is running.'}), 500
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        return jsonify({'error': 'An internal server error occurred.'}), 500

@app.route('/api/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        print(f"Received login request: {data}")
        email = data.get('email')
        password = data.get('password')
        role = data.get('role', 'photographer') # Check which role is attempting to login

        if not email or not password:
            return jsonify({'error': 'Missing credentials'}), 400

        user = None
        if role == 'admin':
            user = admins_collection.find_one({'email': email})
        else:
            user = photographers_collection.find_one({'email': email})
            
        print(f"User found in DB ({role}): {user}")

        # Verify password
        if user and bcrypt.checkpw(password.encode('utf-8'), user['password']):
            print("Password check successful")
            
            # Set session based on role
            if role == 'admin':
                session['admin_logged_in'] = True
            else:
                session['user_id'] = str(user['_id'])

            return jsonify({
                'message': 'Login successful',
                'user': {
                    'name': user['name'],
                    'role': user.get('role', role)
                },
                'redirect': '/admin/dashboard' if role == 'admin' else '/dashboard.html'
            }), 200
        else:
            print("Password check failed")
            return jsonify({'error': 'Invalid credentials'}), 401
    except errors.PyMongoError as e:
        print(f"Database error: {e}")
        return jsonify({'error': 'Database connection failed. Please ensure MongoDB is running.'}), 500
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        return jsonify({'error': 'An internal server error occurred.'}), 500

# Admin - Shoot Types Management
@app.route('/api/shoot-types', methods=['GET'])
def get_shoot_types():
    if client is None or shoot_types_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
    
    shoot_types = []
    for shoot_type in shoot_types_collection.find():
        shoot_type['_id'] = str(shoot_type['_id'])
        shoot_types.append(shoot_type)
    return jsonify(shoot_types)

@app.route('/api/shoot-types', methods=['POST'])
def add_shoot_type():
    if client is None or shoot_types_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
        
    data = request.get_json()
    name = data.get('name')
    if not name:
        return jsonify({'error': 'Missing name'}), 400
    
    icon = data.get('icon', 'fas fa-camera') # Default icon for new types
    description = data.get('description', 'Custom photography category')

    shoot_types_collection.insert_one({'name': name, 'icon': icon, 'description': description})
    return jsonify({'message': 'Shoot type added successfully'}), 201

@app.route('/api/shoot-types/<id>', methods=['PUT'])
def update_shoot_type(id):
    if client is None or shoot_types_collection is None:
        return jsonify({'error': 'Database not connected'}), 500

    data = request.get_json()
    name = data.get('name')
    if not name:
        return jsonify({'error': 'Missing name'}), 400

    result = shoot_types_collection.update_one({'_id': ObjectId(id)}, {'$set': {'name': name}})
    if result.matched_count == 0:
        return jsonify({'error': 'Shoot type not found'}), 404
    return jsonify({'message': 'Shoot type updated successfully'})

@app.route('/api/shoot-types/<id>', methods=['DELETE'])
def delete_shoot_type(id):
    if client is None or shoot_types_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
        
    result = shoot_types_collection.delete_one({'_id': ObjectId(id)})
    if result.deleted_count == 0:
        return jsonify({'error': 'Shoot type not found'}), 404
    return jsonify({'message': 'Shoot type deleted successfully'})

# Admin - AI Suggestions Management
@app.route('/api/ai-suggestions', methods=['GET'])
def get_ai_suggestions():
    if client is None or ai_suggestions_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
    
    ai_suggestions = []
    for suggestion in ai_suggestions_collection.find():
        suggestion['_id'] = str(suggestion['_id'])
        ai_suggestions.append(suggestion)
    return jsonify(ai_suggestions)

@app.route('/api/ai-suggestions', methods=['POST'])
def add_ai_suggestion():
    if client is None or ai_suggestions_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
        
    data = request.get_json()
    suggestion_text = data.get('suggestion')
    if not suggestion_text:
        return jsonify({'error': 'Missing suggestion text'}), 400

    ai_suggestions_collection.insert_one({'suggestion': suggestion_text})
    return jsonify({'message': 'AI suggestion added successfully'}), 201

@app.route('/api/ai-suggestions/<id>', methods=['PUT'])
def update_ai_suggestion(id):
    if client is None or ai_suggestions_collection is None:
        return jsonify({'error': 'Database not connected'}), 500

    data = request.get_json()
    suggestion_text = data.get('suggestion')
    if not suggestion_text:
        return jsonify({'error': 'Missing suggestion text'}), 400

    result = ai_suggestions_collection.update_one({'_id': ObjectId(id)}, {'$set': {'suggestion': suggestion_text}})
    if result.matched_count == 0:
        return jsonify({'error': 'AI suggestion not found'}), 404
    return jsonify({'message': 'AI suggestion updated successfully'})

@app.route('/api/ai-suggestions/<id>', methods=['DELETE'])
def delete_ai_suggestion(id):
    if client is None or ai_suggestions_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
        
    result = ai_suggestions_collection.delete_one({'_id': ObjectId(id)})
    if result.deleted_count == 0:
        return jsonify({'error': 'AI suggestion not found'}), 404
    return jsonify({'message': 'AI suggestion deleted successfully'})

# Admin - Poses Management
@app.route('/api/poses', methods=['GET'])
def get_poses():
    if client is None or poses_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
    
    all_poses = []

    # 1. Fetch from Global Poses Collection (Old way)
    if poses_collection is not None:
        for pose in poses_collection.find():
            pose['_id'] = str(pose['_id'])
            all_poses.append(pose)

    # 2. Fetch from Specific Shoot Type Collections (New way)
    # This ensures images added to "Wedding", "Portrait", etc. appear in the portfolio
    if shoot_types_collection is not None:
        for t in shoot_types_collection.find():
            type_name = t.get('name')
            # Check if a collection exists for this shoot type
            # (We check both raw name and sanitized name to be safe)
            safe_name = "".join(x for x in type_name if x.isalnum() or x in " -_").strip()
            
            target_col_name = type_name if type_name in db.list_collection_names() else safe_name
            
            if target_col_name in db.list_collection_names():
                col = db[target_col_name]
                for p in col.find({"category": "pose"}):
                    p['_id'] = str(p['_id'])
                    # Inject shoot_type so the frontend knows where it belongs
                    if 'shoot_type' not in p:
                        p['shoot_type'] = type_name
                    all_poses.append(p)

    return jsonify(all_poses)

@app.route('/api/poses', methods=['POST'])
def upload_pose():
    if client is None or poses_collection is None:
        return jsonify({'error': 'Database not connected'}), 500

    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    
    file = request.files['file']
    shoot_type = request.form.get('shoot_type')
    name = request.form.get('name')

    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    if file:
        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        # Store relative path for frontend access
        db_path = f"uploads/{filename}"
        
        poses_collection.insert_one({
            'name': name,
            'shoot_type': shoot_type,
            'image_path': db_path
        })
        return jsonify({'message': 'Pose uploaded successfully'}), 201

@app.route('/api/poses/<id>', methods=['DELETE'])
def delete_pose(id):
    if client is None:
        return jsonify({'error': 'Database not connected'}), 500
    
    try:
        pose_id = ObjectId(id)
    except:
        return jsonify({'error': 'Invalid ID format'}), 400

    # 1. Try deleting from Global Poses Collection
    if poses_collection is not None:
        if poses_collection.delete_one({'_id': pose_id}).deleted_count > 0:
            return jsonify({'message': 'Pose deleted successfully'})

    # 2. Try deleting from Specific Shoot Type Collections
    if shoot_types_collection is not None:
        for t in shoot_types_collection.find():
            type_name = t.get('name', '')
            if not type_name:
                continue

            # Check both raw name and sanitized name (to match how they are created)
            safe_name = "".join(x for x in type_name if x.isalnum() or x in " -_").strip()
            possible_names = {type_name, safe_name}
            
            for col_name in possible_names:
                if col_name and col_name in db.list_collection_names():
                    if db[col_name].delete_one({'_id': pose_id}).deleted_count > 0:
                        return jsonify({'message': 'Pose deleted successfully'})

    return jsonify({'error': 'Pose not found'}), 404

# Admin - Lighting Rules Management
@app.route('/api/lighting-rules', methods=['GET'])
def get_lighting_rules():
    if client is None or lighting_rules_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
    rules = []
    for rule in lighting_rules_collection.find():
        rule['_id'] = str(rule['_id'])
        rules.append(rule)
    return jsonify(rules)

@app.route('/api/lighting-rules', methods=['POST'])
def add_lighting_rule():
    if client is None or lighting_rules_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
    data = request.get_json()
    lighting_rules_collection.insert_one(data)
    return jsonify({'message': 'Lighting rule added successfully'}), 201

@app.route('/api/lighting-rules/<id>', methods=['DELETE'])
def delete_lighting_rule(id):
    if client is None or lighting_rules_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
    result = lighting_rules_collection.delete_one({'_id': ObjectId(id)})
    if result.deleted_count == 0:
        return jsonify({'error': 'Rule not found'}), 404
    return jsonify({'message': 'Rule deleted successfully'})

# Admin - User Management
@app.route('/api/users', methods=['GET'])
def get_users():
    if client is None or photographers_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
    
    users = []
    for user in photographers_collection.find():
        user['_id'] = str(user['_id'])
        user.pop('password', None)  # Do not return password hash
        users.append(user)
    return jsonify(users)

@app.route('/api/users/<id>', methods=['PUT'])
def update_user(id):
    if client is None or photographers_collection is None:
        return jsonify({'error': 'Database not connected'}), 500

    data = request.get_json()
    # Exclude password from being updated this way for security reasons
    update_data = {k: v for k, v in data.items() if k != 'password'}

    result = photographers_collection.update_one({'_id': ObjectId(id)}, {'$set': update_data})
    if result.matched_count == 0:
        return jsonify({'error': 'User not found'}), 404
    return jsonify({'message': 'User updated successfully'})

@app.route('/api/users/<id>', methods=['DELETE'])
def delete_user(id):
    if client is None or photographers_collection is None:
        return jsonify({'error': 'Database not connected'}), 500
        
    result = photographers_collection.delete_one({'_id': ObjectId(id)})
    if result.deleted_count == 0:
        return jsonify({'error': 'User not found'}), 404
    return jsonify({'message': 'User deleted successfully'})

# Admin - Analytics
@app.route('/api/analytics', methods=['GET'])
def get_analytics():
    if client is None or photographers_collection is None or shoot_types_collection is None or ai_suggestions_collection is None:
        return jsonify({'error': 'Database not connected'}), 500

    num_users = photographers_collection.count_documents({})
    num_shoot_types = shoot_types_collection.count_documents({})
    num_ai_suggestions = ai_suggestions_collection.count_documents({})

    return jsonify({
        'num_users': num_users,
        'num_shoot_types': num_shoot_types,
        'num_ai_suggestions': num_ai_suggestions
    })

def initialize_db():
    if client is None or admins_collection is None:
        return
        
    try:
        email = 'admin@photomind.com'
        password = 'password'
        hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        
        # Upsert: Update if exists, Insert if not. This ensures password is always 'password' on restart.
        admins_collection.update_one(
            {'email': email},
            {'$set': {'name': 'Admin', 'password': hashed_password, 'role': 'admin'}},
            upsert=True
        )
        print(f"Admin user '{email}' ensured with password '{password}'.")
            
    except Exception as e:
        print(f"Error creating admin user: {e}")

    # Seed Default Shoot Types if collection is empty
    if shoot_types_collection is not None and shoot_types_collection.count_documents({}) == 0:
        defaults = [
            {"name": "Wedding", "icon": "fas fa-rings", "description": "Romantic lighting & candid moments"},
            {"name": "Portrait", "icon": "fas fa-user", "description": "Focus on facial features & depth"},
            {"name": "Outdoor", "icon": "fas fa-tree", "description": "Natural light & landscapes"},
            {"name": "Event", "icon": "fas fa-glass-cheers", "description": "Low light & dynamic action"},
            {"name": "Product", "icon": "fas fa-box-open", "description": "Studio lighting & details"},
            {"name": "Night", "icon": "fas fa-moon", "description": "Long exposure & ISO settings"},
            {"name": "Fashion", "icon": "fas fa-tshirt", "description": "Trendy styles & poses"}
        ]
        try:
            shoot_types_collection.insert_many(defaults)
            print("Seeded default shoot types.")
        except Exception as e:
            print(f"Error seeding shoot types: {e}")

if __name__ == '__main__':
    initialize_db()
    print("Starting Flask Server on port 5000...")
    app.run(debug=True, port=5000)
