// State to track current role
let currentRole = 'photographer';

// DOM Elements
const btnPhotographer = document.getElementById('btn-photographer');
const btnAdmin = document.getElementById('btn-admin');
const formTitle = document.getElementById('form-title');
const authForm = document.getElementById('authForm');
const emailInput = document.getElementById('email');
const passwordInput = document.getElementById('password');

// Register Elements
const registerForm = document.getElementById('registerForm');
const showRegisterBtn = document.getElementById('show-register');
const showLoginBtn = document.getElementById('show-login');
const regNameInput = document.getElementById('reg-name');
const regEmailInput = document.getElementById('reg-email');
const regPasswordInput = document.getElementById('reg-password');

// Registration Link Container (to hide/show)
const registerLinkContainer = showRegisterBtn ? showRegisterBtn.parentElement : null;

// Function to switch roles
function setRole(role) {
    currentRole = role;

    if (role === 'photographer') {
        if (btnPhotographer) btnPhotographer.classList.add('active');
        if (btnAdmin) btnAdmin.classList.remove('active');
        if (formTitle) formTitle.innerText = 'Photographer Login';
        document.documentElement.style.setProperty('--primary-color', '#f1c40f'); // Gold
        
        // Show registration link
        if (registerLinkContainer) registerLinkContainer.style.display = 'block';
    } else {
        if (btnAdmin) btnAdmin.classList.add('active');
        if (btnPhotographer) btnPhotographer.classList.remove('active');
        if (formTitle) formTitle.innerText = 'Admin Console Login';
        document.documentElement.style.setProperty('--primary-color', '#e74c3c'); // Red for Admin
        
        // Hide registration link (Admins cannot register)
        if (registerLinkContainer) registerLinkContainer.style.display = 'none';
        
        // Ensure we are on login form
        if (authForm) authForm.style.display = 'block';
        if (registerForm) registerForm.style.display = 'none';
    }
}

// Toggle between Login and Register
if (showRegisterBtn && showLoginBtn) {
    showRegisterBtn.addEventListener('click', (e) => {
        e.preventDefault();
        authForm.style.display = 'none';
        registerForm.style.display = 'block';
    });

    showLoginBtn.addEventListener('click', (e) => {
        e.preventDefault();
        registerForm.style.display = 'none';
        authForm.style.display = 'block';
    });
}

// Handle Login Submission
if (authForm) {
    authForm.addEventListener('submit', async function(e) {
    e.preventDefault();
    
    const email = emailInput.value;
    const password = passwordInput.value;

    console.log('Logging in with:', { email, password });

    try {
        const response = await fetch('/api/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password, role: currentRole })
        });

        const data = await response.json();

        if (response.ok) {
                // Set login state
                localStorage.setItem('isLoggedIn', 'true');
                localStorage.setItem('userName', data.user.name);
                alert(`Welcome back, ${data.user.name}!`);
                
                // Redirect to the dashboard
                window.location.href = data.redirect;
        } else {
            alert(data.error || 'Login failed');
        }
    } catch (error) {
        console.error('Error:', error);
        alert('Server error. Is the backend running?');
    }
});
}

// Handle Register Submission
if (registerForm) {
    registerForm.addEventListener('submit', async function(e) {
        e.preventDefault();

        const name = regNameInput.value;
        const email = regEmailInput.value;
        const password = regPasswordInput.value;

        try {
            const response = await fetch('/api/register', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, email, password, role: currentRole })
            });

            const data = await response.json();

            if (response.ok) {
                alert('Registration successful! Please login.');
                registerForm.style.display = 'none';
                authForm.style.display = 'block';
            } else {
                alert(data.error || 'Registration failed');
            }
        } catch (error) {
            console.error('Error:', error);
            alert('Server error. Is the backend running?');
        }
    });
}

// --- Chatbot Logic ---
document.addEventListener('DOMContentLoaded', () => {
    // Inject Chatbot HTML if it doesn't exist
    if (!document.getElementById('chatbot-container') && document.body) {
        const chatbotHTML = `
            <button id="chatbot-toggle-btn" class="chatbot-toggle-btn">
                <i class="fas fa-comment-dots"></i>
            </button>
            <div id="chatbot-container" class="chatbot-container" style="display: none;">
                <div class="chat-header">
                    <span><i class="fas fa-robot"></i> AI Guide</span>
                    <button id="chatbot-close-btn" class="chatbot-close-btn"><i class="fas fa-times"></i></button>
                </div>
                <div id="chat-messages" class="chat-messages">
                    <div class="chat-msg bot">Hello! I'm your AI photography assistant. Ask me about poses, lighting, or settings.</div>
                </div>
                <div class="chat-input-area">
                    <input type="text" id="chat-input" placeholder="Ask a question...">
                    <button id="chat-send-btn"><i class="fas fa-paper-plane"></i> Send</button>
                </div>
            </div>
        `;
        document.body.insertAdjacentHTML('beforeend', chatbotHTML);
    }

    const chatInput = document.getElementById('chat-input');
    const chatSendBtn = document.getElementById('chat-send-btn');
    const chatMessages = document.getElementById('chat-messages');
    const chatbotContainer = document.getElementById('chatbot-container');
    const chatbotToggleBtn = document.getElementById('chatbot-toggle-btn');
    const chatbotCloseBtn = document.getElementById('chatbot-close-btn');

    // Toggle Logic
    if (chatbotToggleBtn && chatbotContainer) {
        chatbotToggleBtn.addEventListener('click', () => {
            chatbotContainer.style.display = 'flex';
            chatbotToggleBtn.style.display = 'none';
        });
    }

    if (chatbotCloseBtn && chatbotContainer) {
        chatbotCloseBtn.addEventListener('click', () => {
            chatbotContainer.style.display = 'none';
            chatbotToggleBtn.style.display = 'flex';
        });
    }

    if (!chatInput || !chatSendBtn || !chatMessages) {
        // Chatbot elements not found on this page (e.g. login page)
        return;
    }

    console.log("Chatbot initialized.");

    async function sendChatMessage() {
        const message = chatInput.value.trim();
        if (!message) return;

        // Display User Message
        chatMessages.innerHTML += `<div class="chat-msg user"><strong>You:</strong> ${message}</div>`;
        chatInput.value = '';

        try {
            const response = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: message })
            });
            const data = await response.json();
            
            // Display Bot Response
            chatMessages.innerHTML += `<div class="chat-msg bot"><strong>Guide:</strong> ${data.response}</div>`;
            chatMessages.scrollTop = chatMessages.scrollHeight; // Auto scroll
        } catch (error) {
            console.error('Chat Error:', error);
            chatMessages.innerHTML += `<div class="chat-msg bot text-danger">Error connecting to guide.</div>`;
        }
    }

    chatSendBtn.addEventListener('click', sendChatMessage);
    chatInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendChatMessage();
    });
});

// Check for user greeting on dashboard
const userGreeting = document.getElementById('user-greeting');
if (userGreeting) {
    const storedName = localStorage.getItem('userName');
    if (storedName) {
        userGreeting.innerText = `Welcome, ${storedName}`;
    }
}

// --- Modal Logic ---
const loginModal = document.getElementById('login-modal');
const loginBtn = document.getElementById('login-trigger');
const closeBtn = document.querySelector('.close-btn');

// Open Modal
if (loginBtn) {
    loginBtn.addEventListener('click', () => {
        loginModal.classList.add('active');
    });
}

// Close Modal
if (closeBtn) {
    closeBtn.addEventListener('click', () => {
        loginModal.classList.remove('active');
    });
}

// Close when clicking outside the container
window.addEventListener('click', (e) => {
    if (e.target === loginModal) {
        loginModal.classList.remove('active');
    }
});

// --- Dashboard Logic (Shoot Selection) ---

function selectShootType(type) {
    console.log(`Shoot type selected: ${type}`);

    // Check if user is logged in
    const isLoggedIn = localStorage.getItem('isLoggedIn') === 'true';

    if (!isLoggedIn) {
        alert("Please login or register to access AI suggestions.");
        if(loginModal) loginModal.classList.add('active');
        return;
    }
    
    // Save the selection to LocalStorage so we can use it in the next module
    localStorage.setItem('selectedShootType', type);

    // Redirect to the workspace
    window.location.href = `/workspace.html?type=${encodeURIComponent(type)}`;
}

function logout() {
    localStorage.removeItem('isLoggedIn');
    window.location.href = 'index.html';
}

// --- Workspace Logic ---
document.addEventListener('DOMContentLoaded', () => {
    const workspaceTitle = document.getElementById('workspace-title');
    const portfolioGrid = document.getElementById('portfolio-grid');
    
    // Only run this if we are on the workspace page
    if (workspaceTitle) {
        const urlParams = new URLSearchParams(window.location.search);
        const type = urlParams.get('type') || localStorage.getItem('selectedShootType');
        
        if (!type) {
            // If no type selected, go back to dashboard
            window.location.href = '/dashboard.html';
            return;
        }
        
        workspaceTitle.textContent = `${type} Photography Workspace`;
        loadWorkspaceData(type);
    }

    // Only run this if we are on the portfolio page
    if (portfolioGrid) {
        loadPortfolio();
    }
});

async function loadWorkspaceData(type) {
    try {
        const response = await fetch(`/api/workspace-data?type=${encodeURIComponent(type)}`);
        
        if (response.status === 401) {
            alert("Session expired. Please login again to access the workspace.");
            window.location.href = '/';
            return;
        }

        const data = await response.json();

        // Render Rules
        const rulesContainer = document.getElementById('rules-container');
        rulesContainer.innerHTML = '';
        if (data.rules && data.rules.length > 0) {
            data.rules.forEach(rule => {
                rulesContainer.innerHTML += `<div class="rule-card">${rule.rule}</div>`;
            });
        } else {
            rulesContainer.innerHTML = '<p class="text-muted">No specific rules found for this category.</p>';
        }

        // Render Poses
        const posesContainer = document.getElementById('poses-container');
        posesContainer.innerHTML = '';
        if (data.poses && data.poses.length > 0) {
            data.poses.forEach(pose => {
                // Determine image source: Local path or Remote URL
                let imgSrc = pose.image_path ? `/static/${pose.image_path}` : pose.image_url;
                let isFolder = false;

                // Check if it is a Google Drive Folder link
                if (imgSrc && imgSrc.includes('drive.google.com/drive/folders')) {
                    isFolder = true;
                    // Use a generic folder icon for folder links
                    imgSrc = 'https://ssl.gstatic.com/images/branding/product/1x/drive_2020q4_48dp.png';
                }

                posesContainer.innerHTML += `
                    <div class="col-6 mb-3">
                        <div class="card bg-dark text-white">
                            <img src="${imgSrc}" class="pose-img" alt="${pose.name}" style="${isFolder ? 'padding: 20px; object-fit: contain;' : ''}" referrerpolicy="no-referrer" onerror="console.error('Failed to load:', '${imgSrc}'); this.onerror=null; this.src='https://placehold.co/600x400?text=Check+Drive+Permissions'; this.style.opacity='0.5';">
                            <div class="card-footer p-2 text-center small">
                                ${pose.name}
                                ${isFolder ? `<br><a href="${pose.image_url}" target="_blank" class="text-warning">Open Drive Folder</a>` : ''}
                            </div>
                        </div>
                    </div>`;
            });
        } else {
            posesContainer.innerHTML = '<p class="text-muted">No poses uploaded yet for this category.</p>';
        }

    } catch (error) {
        console.error('Error loading workspace data:', error);
    }
}

async function loadPortfolio() {
    const grid = document.getElementById('portfolio-grid');
    try {
        const response = await fetch('/api/poses');
        const poses = await response.json();

        grid.innerHTML = '';

        if (poses.length === 0) {
            grid.innerHTML = '<p style="grid-column: 1/-1; text-align: center; color: var(--text-muted);">No portfolio items found.</p>';
            return;
        }

        poses.forEach(pose => {
            // Determine image source: Local path or Remote URL
            let imgSrc = pose.image_path ? `/static/${pose.image_path}` : pose.image_url;
            let isFolder = false;

            // Check if it is a Google Drive Folder link
            if (imgSrc && imgSrc.includes('drive.google.com/drive/folders')) {
                isFolder = true;
                imgSrc = 'https://ssl.gstatic.com/images/branding/product/1x/drive_2020q4_48dp.png';
            }

            const card = document.createElement('div');
            card.className = 'shoot-card';
            card.innerHTML = `
                <img src="${imgSrc}" class="pose-img" alt="${pose.name}" style="${isFolder ? 'padding: 20px; object-fit: contain;' : ''}" referrerpolicy="no-referrer" onerror="console.error('Failed to load:', '${imgSrc}'); this.onerror=null; this.src='https://placehold.co/600x400?text=Check+Drive+Permissions'; this.style.opacity='0.5';">
                <h3>${pose.name}</h3>
                <p>${pose.shoot_type || 'Portfolio'}</p>
                ${isFolder ? `<a href="${pose.image_url}" target="_blank" style="display:block; text-align:center; margin-bottom:10px; color:var(--primary-color);">Open Drive Folder</a>` : ''}
            `;
            grid.appendChild(card);
        });
    } catch (error) {
        console.error('Error loading portfolio:', error);
        grid.innerHTML = '<p style="grid-column: 1/-1; text-align: center; color: red;">Failed to load portfolio items.</p>';
    }
}

// --- Admin Logic (Add Shoot Type) ---
const addShootTypeForm = document.getElementById('add-shoot-type-form');
if (addShootTypeForm) {
    addShootTypeForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const typeInput = document.getElementById('new-shoot-type-name');
        const typeName = typeInput.value.trim();

        if (!typeName) {
            alert('Please enter a shoot type name.');
            return;
        }

        try {
            const response = await fetch('/api/add-shoot-type', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ type: typeName })
            });

            const data = await response.json();

            if (response.ok) {
                alert(`Shoot type "${typeName}" created successfully!`);
                typeInput.value = '';
                // Refresh the page to show the new type if it's listed
                window.location.reload();
            } else {
                alert(data.error || 'Failed to create shoot type.');
            }
        } catch (error) {
            console.error('Error:', error);
            alert('Server error while adding shoot type.');
        }
    });
}
