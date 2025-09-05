/**
 * Chat Box AI Chat Interface
 * Advanced UI/UX functionality for the chat window interface
 */

// DOM Elements
const elements = {
  // Main panels
  chatPanel: document.getElementById('chatPanel'),
  logsPanel: document.getElementById('logsPanel'),
  
  // Chat elements
  chatMessages: document.getElementById('chatMessages'),
  messageInput: document.getElementById('messageInput'),
  sendBtn: document.getElementById('sendBtn'),
  uploadBtn: document.getElementById('uploadBtn'),
  
  // Process controls
  pauseBtn: document.getElementById('pauseBtn'),
  stopBtn: document.getElementById('stopBtn'),
  changeBtn: document.getElementById('changeBtn'),
  newChatBtn: document.getElementById('newChatBtn'),
  
  // Parameters section
  toggleParamsBtn: document.getElementById('toggleParamsBtn'),
  paramsSection: document.getElementById('paramsSection'),
  saveParamsBtn: document.getElementById('saveParamsBtn'),
  
  // Logs and history
  logsOutput: document.getElementById('logsOutput'),
  exportLogsBtn: document.getElementById('exportLogsBtn'),
  clearLogsBtn: document.getElementById('clearLogsBtn'),
  
  // Modals and notifications
  loginModal: document.getElementById('loginModal'),
  loginForm: document.getElementById('loginForm'),
  oauthLogin: document.getElementById('oauthLogin'),
  errorModal: document.getElementById('errorModal'),
  notificationToast: document.getElementById('notificationToast'),
  closeToastBtn: document.getElementById('closeToastBtn'),
  
  // Theme toggles
  themeToggle: document.getElementById('themeToggle'),
  loginThemeToggle: document.getElementById('loginThemeToggle'),
  
  // Menus
  userMenuBtn: document.getElementById('userMenuBtn'),
  userMenu: document.getElementById('userMenu'),
  logoutBtn: document.getElementById('logoutBtn'),
  viewOptionsBtn: document.getElementById('viewOptionsBtn'),
  viewOptionsMenu: document.getElementById('viewOptionsMenu'),
};

// State management
const state = {
  darkMode: localStorage.getItem('darkMode') === 'true' || 
           (localStorage.getItem('darkMode') === null && 
            window.matchMedia('(prefers-color-scheme: dark)').matches),
  isLoggedIn: false,
  isProcessRunning: false,
  isPaused: false,
  autoLogoutTimer: null,
  chatHistory: [],
  requestQueue: [],
  currentEnvironment: 'default',
  savedEnvironments: {},
  activeRole: 'assistant',
  roles: {
    assistant: { name: 'General Assistant', icon: 'robot' },
    coder: { name: 'Code Expert', icon: 'code' },
    security: { name: 'Security Analyst', icon: 'shield-alt' },
    explainer: { name: 'Explainer', icon: 'chalkboard-teacher' }
  }
};

// Constants
const AUTO_LOGOUT_TIME = 30 * 60 * 1000; // 30 minutes
const MAX_CHAT_HISTORY = 50;
const MAX_QUEUE_SIZE = 10;

/**
 * Initialize the application
 */
function initApp() {
  // Set initial theme
  if (state.darkMode) {
    document.documentElement.classList.add('dark');
  }
  
  // Attach event listeners
  attachEventListeners();
  
  // Initialize resizable panels
  initResizablePanels();
  
  // Load saved data from localStorage
  loadSavedData();
  
  // Initialize encryption for sensitive data
  initEncryption();
  
  // Check if user was previously logged in
  checkPreviousSession();
  
  console.log('Chat Box AI Chat Interface initialized');
}

/**
 * Attach all event listeners
 */
function attachEventListeners() {
  // Theme toggles
  elements.themeToggle.addEventListener('click', toggleDarkMode);
  elements.loginThemeToggle.addEventListener('click', toggleDarkMode);
  
  // User menu
  elements.userMenuBtn.addEventListener('click', toggleUserMenu);
  
  // View options menu
  elements.viewOptionsBtn.addEventListener('click', toggleViewOptionsMenu);
  
  // Parameters section
  elements.toggleParamsBtn.addEventListener('click', toggleParamsSection);
  elements.saveParamsBtn.addEventListener('click', saveParameters);
  
  // Login and authentication
  elements.loginForm.addEventListener('submit', handleLogin);
  elements.oauthLogin.addEventListener('click', handleOAuthLogin);
  elements.logoutBtn.addEventListener('click', handleLogout);
  
  // Process controls
  elements.pauseBtn.addEventListener('click', togglePauseProcess);
  elements.stopBtn.addEventListener('click', stopProcess);
  elements.changeBtn.addEventListener('click', changeRequest);
  elements.newChatBtn.addEventListener('click', startNewChat);
  
  // Chat functionality
  elements.sendBtn.addEventListener('click', sendMessage);
  elements.messageInput.addEventListener('keypress', handleMessageInputKeypress);
  elements.uploadBtn.addEventListener('click', handleFileUpload);
  
  // Logs management
  elements.exportLogsBtn.addEventListener('click', exportLogs);
  elements.clearLogsBtn.addEventListener('click', clearLogs);
  
  // Notification toast
  elements.closeToastBtn.addEventListener('click', hideNotification);
  
  // Error modal
  document.getElementById('closeErrorBtn').addEventListener('click', hideErrorModal);
  document.getElementById('retryErrorBtn').addEventListener('click', retryAfterError);
  document.getElementById('ignoreErrorBtn').addEventListener('click', ignoreError);
  
  // Close menus when clicking outside
  document.addEventListener('click', handleOutsideClick);
  
  // Reset auto-logout timer on user activity
  ['click', 'keypress', 'scroll', 'mousemove'].forEach(event => {
    document.addEventListener(event, resetAutoLogoutTimer);
  });
}

/**
 * Initialize resizable panels
 */
function initResizablePanels() {
  let isResizing = false;
  const container = document.querySelector('.flex.h-screen');
  
  // Create a resizer element if it doesn't exist
  let resizer = document.querySelector('.gutter.gutter-horizontal');
  if (!resizer) {
    resizer = document.createElement('div');
    resizer.className = 'gutter gutter-horizontal w-1 cursor-col-resize';
    container.insertBefore(resizer, elements.logsPanel);
  }
  
  resizer.addEventListener('mousedown', (e) => {
    isResizing = true;
    document.body.style.cursor = 'col-resize';
    document.addEventListener('mousemove', handleMouseMove);
    document.addEventListener('mouseup', () => {
      isResizing = false;
      document.body.style.cursor = '';
      document.removeEventListener('mousemove', handleMouseMove);
      
      // Save panel sizes to localStorage
      savePanelSizes();
    });
  });
  
  function handleMouseMove(e) {
    if (!isResizing) return;
    const containerWidth = container.offsetWidth;
    const percentage = (e.clientX / containerWidth) * 100;
    
    // Limit the minimum width
    if (percentage < 20 || percentage > 80) return;
    
    elements.chatPanel.style.width = `${percentage}%`;
    elements.logsPanel.style.width = `${100 - percentage}%`;
  }
  
  // Load saved panel sizes
  loadPanelSizes();
}

/**
 * Save panel sizes to localStorage
 */
function savePanelSizes() {
  const chatPanelWidth = elements.chatPanel.style.width;
  const logsPanelWidth = elements.logsPanel.style.width;
  
  if (chatPanelWidth && logsPanelWidth) {
    localStorage.setItem('chatPanelWidth', chatPanelWidth);
    localStorage.setItem('logsPanelWidth', logsPanelWidth);
  }
}

/**
 * Load panel sizes from localStorage
 */
function loadPanelSizes() {
  const chatPanelWidth = localStorage.getItem('chatPanelWidth');
  const logsPanelWidth = localStorage.getItem('logsPanelWidth');
  
  if (chatPanelWidth && logsPanelWidth) {
    elements.chatPanel.style.width = chatPanelWidth;
    elements.logsPanel.style.width = logsPanelWidth;
  } else {
    // Default sizes
    elements.chatPanel.style.width = '50%';
    elements.logsPanel.style.width = '50%';
  }
}

/**
 * Toggle dark mode
 */
function toggleDarkMode() {
  state.darkMode = !state.darkMode;
  document.documentElement.classList.toggle('dark');
  localStorage.setItem('darkMode', state.darkMode);
}

/**
 * Toggle user menu
 */
function toggleUserMenu() {
  elements.userMenu.classList.toggle('hidden');
}

/**
 * Toggle view options menu
 */
function toggleViewOptionsMenu() {
  elements.viewOptionsMenu.classList.toggle('hidden');
}

/**
 * Handle clicks outside of menus to close them
 */
function handleOutsideClick(e) {
  if (!elements.userMenuBtn.contains(e.target) && !elements.userMenu.contains(e.target)) {
    elements.userMenu.classList.add('hidden');
  }
  if (!elements.viewOptionsBtn.contains(e.target) && !elements.viewOptionsMenu.contains(e.target)) {
    elements.viewOptionsMenu.classList.add('hidden');
  }
}

/**
 * Toggle parameters section
 */
function toggleParamsSection() {
  const isExpanded = elements.paramsSection.style.maxHeight !== '0px';
  elements.paramsSection.style.maxHeight = isExpanded ? '0px' : '250px';
  elements.toggleParamsBtn.innerHTML = isExpanded ? 
    '<i class="fas fa-chevron-down"></i> Show Additional Parameters' : 
    '<i class="fas fa-chevron-up"></i> Hide Additional Parameters';
}

/**
 * Save parameters to current environment
 */
function saveParameters() {
  const params = {
    targetUrl: document.getElementById('targetUrl').value,
    scanType: document.getElementById('scanType').value,
    apiKey: encryptData(document.getElementById('apiKey').value),
    timeout: document.getElementById('timeout').value
  };
  
  // Save to current environment
  state.savedEnvironments[state.currentEnvironment] = params;
  localStorage.setItem('savedEnvironments', JSON.stringify(state.savedEnvironments));
  
  showNotification('Parameters Saved', 'Your parameters have been saved to the current environment.');
}

/**
 * Handle login form submission
 */
function handleLogin(e) {
  e.preventDefault();
  const username = document.getElementById('username').value;
  const password = document.getElementById('password').value;
  const remember = document.getElementById('remember').checked;
  
  // In a real app, you would validate credentials with a server
  // For demo purposes, we'll just accept any input
  
  if (username && password) {
    state.isLoggedIn = true;
    elements.loginModal.classList.add('hidden');
    
    // Save login state if remember is checked
    if (remember) {
      localStorage.setItem('isLoggedIn', 'true');
      localStorage.setItem('username', encryptData(username));
      // Never store passwords in localStorage in a real app
    }
    
    // Start auto-logout timer
    startAutoLogoutTimer();
    
    // Add log entry
    addLogEntry(`User ${username} logged in`, 'success');
  } else {
    showErrorModal('Login Error', 'Please enter both username and password.');
  }
}

/**
 * Handle OAuth login
 */
function handleOAuthLogin() {
  // In a real app, you would redirect to OAuth provider
  // For demo purposes, we'll just simulate a successful login
  
  state.isLoggedIn = true;
  elements.loginModal.classList.add('hidden');
  
  // Start auto-logout timer
  startAutoLogoutTimer();
  
  // Add log entry
  addLogEntry('User logged in via OAuth', 'success');
}

/**
 * Handle logout
 */
function handleLogout() {
  state.isLoggedIn = false;
  elements.loginModal.classList.remove('hidden');
  elements.userMenu.classList.add('hidden');
  
  // Clear login state
  localStorage.removeItem('isLoggedIn');
  localStorage.removeItem('username');
  
  // Clear auto-logout timer
  clearAutoLogoutTimer();
  
  // Add log entry
  addLogEntry('User logged out', 'info');
}

/**
 * Check for previous session
 */
function checkPreviousSession() {
  const isLoggedIn = localStorage.getItem('isLoggedIn') === 'true';
  
  if (isLoggedIn) {
    state.isLoggedIn = true;
    elements.loginModal.classList.add('hidden');
    
    // Start auto-logout timer
    startAutoLogoutTimer();
    
    // Add log entry
    const username = localStorage.getItem('username');
    addLogEntry(`User ${username ? decryptData(username) : 'unknown'} session restored`, 'info');
  }
}

/**
 * Start auto-logout timer
 */
function startAutoLogoutTimer() {
  clearAutoLogoutTimer();
  state.autoLogoutTimer = setTimeout(() => {
    handleLogout();
    showNotification('Session Expired', 'You have been logged out due to inactivity.');
  }, AUTO_LOGOUT_TIME);
}

/**
 * Clear auto-logout timer
 */
function clearAutoLogoutTimer() {
  clearTimeout(state.autoLogoutTimer);
}

/**
 * Reset auto-logout timer on user activity
 */
function resetAutoLogoutTimer() {
  if (state.isLoggedIn) {
    startAutoLogoutTimer();
  }
}

/**
 * Toggle pause/resume process
 */
function togglePauseProcess() {
  state.isPaused = !state.isPaused;
  
  elements.pauseBtn.innerHTML = state.isPaused ? 
    '<i class="fas fa-play mr-1"></i> Resume' : 
    '<i class="fas fa-pause mr-1"></i> Pause';
  elements.pauseBtn.classList.toggle('bg-yellow-500');
  elements.pauseBtn.classList.toggle('bg-green-500');
  elements.pauseBtn.classList.toggle('hover:bg-yellow-600');
  elements.pauseBtn.classList.toggle('hover:bg-green-600');
  
  // Add log entry
  addLogEntry(`Process ${state.isPaused ? 'paused' : 'resumed'}`, state.isPaused ? 'warning' : 'info');
  
  // Show notification
  showNotification(state.isPaused ? 'Process Paused' : 'Process Resumed', 
                   state.isPaused ? 'The current process has been paused.' : 'The process has been resumed.');
}

/**
 * Stop the current process
 */
function stopProcess() {
  if (!state.isProcessRunning) return;
  
  // Show confirmation dialog
  showErrorModal('Confirm Stop', 'Are you sure you want to stop the current process? This action cannot be undone.', 
    () => {
      state.isProcessRunning = false;
      state.isPaused = false;
      
      // Reset pause button
      elements.pauseBtn.innerHTML = '<i class="fas fa-pause mr-1"></i> Pause';
      elements.pauseBtn.classList.remove('bg-green-500', 'hover:bg-green-600');
      elements.pauseBtn.classList.add('bg-yellow-500', 'hover:bg-yellow-600');
      
      // Add log entry
      addLogEntry('Process stopped by user', 'error');
      
      // Show notification
      showNotification('Process Stopped', 'The current process has been stopped.');
    }
  );
}

/**
 * Change the current request
 */
function changeRequest() {
  // Toggle parameters section to show it
  if (elements.paramsSection.style.maxHeight === '0px') {
    toggleParamsSection();
  }
  
  // Add log entry
  addLogEntry('User requested to change parameters', 'info');
  
  // Show notification
  showNotification('Change Request', 'You can modify your request parameters and resubmit.');
}

/**
 * Start a new chat
 */
function startNewChat() {
  // Clear chat messages
  elements.chatMessages.innerHTML = `
    <div class="flex items-start space-x-3 animate-fade-in">
      <div class="flex-shrink-0 bg-primary-100 dark:bg-primary-900 rounded-full p-2">
        <i class="fas fa-robot text-primary-600 dark:text-primary-400"></i>
      </div>
      <div class="flex-1">
        <div class="bg-gray-100 dark:bg-gray-700 rounded-lg p-3">
          <p class="text-sm">Hello! I'm Chat Box AI, your cybersecurity assistant. How can I help you today?</p>
        </div>
        <div class="mt-1 text-xs text-gray-500 dark:text-gray-400 flex items-center">
          <span>${new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}</span>
          <div class="flex space-x-2 ml-2">
            <button class="hover:text-gray-700 dark:hover:text-gray-300" title="Copy to clipboard">
              <i class="fas fa-copy"></i>
            </button>
            <button class="hover:text-gray-700 dark:hover:text-gray-300" title="Save response">
              <i class="fas fa-bookmark"></i>
            </button>
          </div>
        </div>
      </div>
    </div>
  `;
  
  // Clear logs
  elements.logsOutput.querySelector('.space-y-1').innerHTML = `
    <div class="text-gray-500 dark:text-gray-400">[${new Date().toLocaleTimeString()}] Starting new session...</div>
    <div class="text-blue-600 dark:text-blue-400">[${new Date().toLocaleTimeString()}] INFO: Chat Box AI ready for new requests</div>
  `;
  
  // Reset state
  state.isProcessRunning = false;
  state.isPaused = false;
  
  // Reset pause button
  elements.pauseBtn.innerHTML = '<i class="fas fa-pause mr-1"></i> Pause';
  elements.pauseBtn.classList.remove('bg-green-500', 'hover:bg-green-600');
  elements.pauseBtn.classList.add('bg-yellow-500', 'hover:bg-yellow-600');
  
  // Clear chat history for current session
  state.chatHistory = [];
  
  // Add welcome message to chat history
  state.chatHistory.push({
    role: 'assistant',
    content: 'Hello! I\'m Chat Box AI, your cybersecurity assistant. How can I help you today?',
    timestamp: new Date().toISOString()
  });
  
  // Show notification
  showNotification('New Chat', 'Started a new chat session.');
}

/**
 * Send a message
 */
function sendMessage() {
  const message = elements.messageInput.value.trim();
  if (!message) return;
  
  // Add user message to chat
  const timestamp = new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
  const userMessageHTML = `
    <div class="flex items-start space-x-3 animate-fade-in">
      <div class="flex-shrink-0 bg-blue-100 dark:bg-blue-900 rounded-full p-2">
        <i class="fas fa-user text-blue-600 dark:text-blue-400"></i>
      </div>
      <div class="flex-1">
        <div class="bg-blue-100 dark:bg-blue-900 rounded-lg p-3">
          <p class="text-sm">${escapeHTML(message)}</p>
        </div>
        <div class="mt-1 text-xs text-gray-500 dark:text-gray-400">
          <span>${timestamp}</span>
        </div>
      </div>
    </div>
  `;
  elements.chatMessages.insertAdjacentHTML('beforeend', userMessageHTML);
  elements.messageInput.value = '';
  
  // Add to chat history
  state.chatHistory.push({
    role: 'user',
    content: message,
    timestamp: new Date().toISOString()
  });
  
  // Limit chat history size
  if (state.chatHistory.length > MAX_CHAT_HISTORY) {
    state.chatHistory.shift();
  }
  
  // Scroll to bottom
  elements.chatMessages.scrollTop = elements.chatMessages.scrollHeight;
  
  // Add log entry
  addLogEntry(`User message: ${message}`, 'info');
  
  // Set process as running
  state.isProcessRunning = true;
  
  // Simulate AI response after a delay
  setTimeout(() => {
    // Add AI typing indicator
    const aiTypingHTML = `
      <div class="flex items-start space-x-3 animate-fade-in" id="ai-typing">
        <div class="flex-shrink-0 bg-primary-100 dark:bg-primary-900 rounded-full p-2">
          <i class="fas fa-robot text-primary-600 dark:text-primary-400"></i>
        </div>
        <div class="flex-1">
          <div class="bg-gray-100 dark:bg-gray-700 rounded-lg p-3">
            <div class="typing-indicator">
              <span></span>
              <span></span>
              <span></span>
            </div>
          </div>
        </div>
      </div>
    `;
    elements.chatMessages.insertAdjacentHTML('beforeend', aiTypingHTML);
    elements.chatMessages.scrollTop = elements.chatMessages.scrollHeight;
    
    // Simulate AI response generation
    setTimeout(() => {
      // Remove typing indicator
      document.getElementById('ai-typing').remove();
      
      // Generate AI response based on user message
      const aiResponse = generateAIResponse(message);
      
      // Add AI response to chat
      const aiMessageHTML = `
        <div class="flex items-start space-x-3 animate-fade-in">
          <div class="flex-shrink-0 bg-primary-100 dark:bg-primary-900 rounded-full p-2">
            <i class="fas fa-robot text-primary-600 dark:text-primary-400"></i>
          </div>
          <div class="flex-1">
            <div class="bg-gray-100 dark:bg-gray-700 rounded-lg p-3">
              <p class="text-sm">${aiResponse}</p>
            </div>
            <div class="mt-1 text-xs text-gray-500 dark:text-gray-400 flex items-center">
              <span>${new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}</span>
              <div class="flex space-x-2 ml-2">
                <button class="hover:text-gray-700 dark:hover:text-gray-300" title="Copy to clipboard" onclick="copyToClipboard('${escapeHTML(aiResponse)}')">
                  <i class="fas fa-copy"></i>
                </button>
                <button class="hover:text-gray-700 dark:hover:text-gray-300" title="Save response">
                  <i class="fas fa-bookmark"></i>
                </button>
              </div>
            </div>
          </div>
        </div>
      `;
      elements.chatMessages.insertAdjacentHTML('beforeend', aiMessageHTML);
      elements.chatMessages.scrollTop = elements.chatMessages.scrollHeight;
      
      // Add to chat history
      state.chatHistory.push({
        role: 'assistant',
        content: aiResponse,
        timestamp: new Date().toISOString()
      });
      
      // Add log entry
      addLogEntry(`AI response generated`, 'success');
      
      // Set process as not running
      state.isProcessRunning = false;
    }, 1500);
  }, 500);
}

/**
 * Generate AI response based on user message
 * In a real app, this would call an API
 */
function generateAIResponse(message) {
  // Simple response generation for demo purposes
  if (message.toLowerCase().includes('scan') || message.toLowerCase().includes('vulnerability')) {
    return 'I can help you set up a vulnerability scan. Would you like to scan a specific target or run a general security assessment? I can configure the scan parameters based on your requirements.';
  } else if (message.toLowerCase().includes('password') || message.toLowerCase().includes('crack')) {
    return 'Password testing is an important part of security assessment. I can help you set up tools like Hashcat or John the Ripper for password auditing. What specific password testing do you need assistance with?';
  } else if (message.toLowerCase().includes('network') || message.toLowerCase().includes('reconnaissance')) {
    return 'Network reconnaissance is the first phase of a security assessment. I can help you with tools like Nmap, Masscan, or Recon-ng to gather information about the target network. What specific information are you looking to gather?';
  } else {
    return 'I understand your request. As Chat Box AI, I can assist with various cybersecurity tasks including vulnerability scanning, network reconnaissance, web application testing, and more. Could you provide more details about what you\'d like to accomplish?';
  }
}

/**
 * Handle message input keypress
 */
function handleMessageInputKeypress(e) {
  if (e.key === 'Enter') {
    sendMessage();
  }
}

/**
 * Handle file upload
 */
function handleFileUpload() {
  const input = document.createElement('input');
  input.type = 'file';
  input.accept = '.csv,.json,.txt,.pdf';
  input.onchange = (e) => {
    const file = e.target.files[0];
    if (file) {
      // Add log entry
      addLogEntry(`File uploaded: ${file.name} (${formatFileSize(file.size)})`, 'info');
      
      // Show notification
      showNotification('File Uploaded', `File "${file.name}" has been uploaded.`);
      
      // In a real app, you would handle the file upload here
      // For demo purposes, we'll just add a message about the file
      elements.messageInput.value = `I've uploaded ${file.name} for analysis.`;
    }
  };
  input.click();
}

/**
 * Format file size in human-readable format
 */
function formatFileSize(bytes) {
  if (bytes === 0) return '0 Bytes';
  const k = 1024;
  const sizes = ['Bytes', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

/**
 * Add log entry to the logs output
 */
function addLogEntry(message, level = 'info') {
  const timestamp = new Date().toLocaleTimeString();
  let className = '';
  let prefix = '';
  
  switch (level) {
    case 'info':
      className = 'text-blue-600 dark:text-blue-400';
      prefix = 'INFO';
      break;
    case 'success':
      className = 'text-green-600 dark:text-green-400';
      prefix = 'SUCCESS';
      break;
    case 'warning':
      className = 'text-yellow-600 dark:text-yellow-400';
      prefix = 'WARNING';
      break;
    case 'error':
      className = 'text-red-600 dark:text-red-400';
      prefix = 'ERROR';
      break;
    case 'critical':
      className = 'text-red-600 dark:text-red-400 font-bold';
      prefix = 'CRITICAL';
      break;
    default:
      className = 'text-gray-500 dark:text-gray-400';
      break;
  }
  
  const logEntry = `<div class="${className}">[${timestamp}] ${prefix}: ${escapeHTML(message)}</div>`;
  elements.logsOutput.querySelector('.space-y-1').insertAdjacentHTML('beforeend', logEntry);
  elements.logsOutput.scrollTop = elements.logsOutput.scrollHeight;
}

/**
 * Export logs to a file
 */
function exportLogs() {
  const logs = elements.logsOutput.innerText;
  const blob = new Blob([logs], {type: 'text/plain'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `chat_box_logs_${new Date().toISOString().slice(0,10)}.txt`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  
  // Show notification
  showNotification('Logs Exported', 'Logs have been exported as a text file.');
  
  // Add log entry
  addLogEntry('Logs exported to file', 'info');
}

/**
 * Clear logs
 */
function clearLogs() {
  // In a real app, you would confirm before clearing
  elements.logsOutput.querySelector('.space-y-1').innerHTML = `
    <div class="text-gray-500 dark:text-gray-400">[${new Date().toLocaleTimeString()}] Logs cleared</div>
  `;
  
  // Show notification
  showNotification('Logs Cleared', 'All logs have been cleared.');
  
  // Add log entry
  addLogEntry('Logs cleared by user', 'info');
}

/**
 * Show notification toast
 */
function showNotification(title, message) {
  const notificationTitle = elements.notificationToast.querySelector('h4');
  const notificationMessage = elements.notificationToast.querySelector('p');
  
  notificationTitle.textContent = title;
  notificationMessage.textContent = message;
  elements.notificationToast.classList.remove('hidden');
  
  // Auto-hide after 5 seconds
  setTimeout(() => {
    hideNotification();
  }, 5000);
}

/**
 * Hide notification toast
 */
function hideNotification() {
  elements.notificationToast.classList.add('hidden');
}

/**
 * Show error modal
 */
function showErrorModal(title, message, onRetry = null) {
  const errorTitle = elements.errorModal.querySelector('h2');
  const errorMessage = document.getElementById('errorMessage');
  const retryBtn = document.getElementById('retryErrorBtn');
  
  errorTitle.textContent = title;
  errorMessage.textContent = message;
  elements.errorModal.classList.remove('hidden');
  
  // Set custom retry handler if provided
  if (onRetry) {
    const originalHandler = retryBtn.onclick;
    retryBtn.onclick = () => {
      elements.errorModal.classList.add('hidden');
      onRetry();
      // Restore original handler
      retryBtn.onclick = originalHandler;
    };
  }
}

/**
 * Hide error modal
 */
function hideErrorModal() {
  elements.errorModal.classList.add('hidden');
}

/**
 * Retry after error
 */
function retryAfterError() {
  elements.errorModal.classList.add('hidden');
  showNotification('Retry', 'Retrying the operation...');
  
  // Add log entry
  addLogEntry('Retrying operation after error', 'info');
  
  // In a real app, you would retry the operation here
}

/**
 * Ignore error
 */
function ignoreError() {
  elements.errorModal.classList.add('hidden');
  showNotification('Ignored', 'Error has been ignored. Continuing with the process.');
  
  // Add log entry
  addLogEntry('Error ignored by user', 'warning');
  
  // In a real app, you would continue the process here
}

/**
 * Copy text to clipboard
 */
function copyToClipboard(text) {
  navigator.clipboard.writeText(text).then(() => {
    showNotification('Copied', 'Text copied to clipboard.');
  }).catch(err => {
    console.error('Failed to copy text: ', err);
    showNotification('Copy Failed', 'Failed to copy text to clipboard.');
  });
}

/**
 * Initialize encryption for sensitive data
 * In a real app, you would use a proper encryption library
 */
function initEncryption() {
  // Simple encryption for demo purposes
  // In a real app, use a proper encryption library
}

/**
 * Encrypt sensitive data
 * This is a very basic implementation for demo purposes
 */
function encryptData(data) {
  // In a real app, use a proper encryption method
  return btoa(data);
}

/**
 * Decrypt sensitive data
 * This is a very basic implementation for demo purposes
 */
function decryptData(data) {
  // In a real app, use a proper decryption method
  try {
    return atob(data);
  } catch (e) {
    console.error('Decryption failed:', e);
    return 'decryption_failed';
  }
}

/**
 * Load saved data from localStorage
 */
function loadSavedData() {
  // Load saved environments
  const savedEnvironments = localStorage.getItem('savedEnvironments');
  if (savedEnvironments) {
    try {
      state.savedEnvironments = JSON.parse(savedEnvironments);
    } catch (e) {
      console.error('Failed to parse saved environments:', e);
      state.savedEnvironments = {};
    }
  }
  
  // Load chat history
  const chatHistory = localStorage.getItem('chatHistory');
  if (chatHistory) {
    try {
      state.chatHistory = JSON.parse(chatHistory);
    } catch (e) {
      console.error('Failed to parse chat history:', e);
      state.chatHistory = [];
    }
  }
}

/**
 * Escape HTML to prevent XSS
 */
function escapeHTML(str) {
  return str.replace(/[&<>"']/g, (match) => {
    return {
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;'
    }[match];
  });
}

// Initialize the application when the DOM is fully loaded
document.addEventListener('DOMContentLoaded', initApp);

// Make copyToClipboard available globally
window.copyToClipboard = copyToClipboard;