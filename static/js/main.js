// KLEF Student Portal - Assistant Client Engine
document.addEventListener('DOMContentLoaded', () => {
    
    // State Variables
    let currentRegNo = localStorage.getItem('kl_reg_no') || null;
    let studentName = null;
    
    // DOM Element Bindings
    const chatInputForm = document.getElementById('chatInputForm');
    const chatInput = document.getElementById('chatInput');
    const chatMessages = document.getElementById('chatMessages');
    const clearSessionBtn = document.getElementById('clearSession');
    const headerProfile = document.getElementById('headerProfile');
    
    const dashboardPlaceholder = document.getElementById('dashboardPlaceholder');
    const dashboardContent = document.getElementById('dashboardContent');
    
    // Student profile fields
    const dbStudentName = document.getElementById('dbStudentName');
    const dbRegNo = document.getElementById('dbRegNo');
    const dbBranch = document.getElementById('dbBranch');
    const dbDept = document.getElementById('dbDept');
    const dbCluster = document.getElementById('dbCluster');
    const profileAvatar = document.getElementById('profileAvatar');
    
    // Widget components
    const attendanceCircle = document.getElementById('attendanceCircle');
    const attendanceText = document.getElementById('attendanceText');
    const attConducted = document.getElementById('attConducted');
    const attAttended = document.getElementById('attAttended');
    const timetableList = document.getElementById('timetableList');
    
    const tuitionDueText = document.getElementById('tuitionDueText');
    const tuitionBar = document.getElementById('tuitionBar');
    const crtDueText = document.getElementById('crtDueText');
    const crtBar = document.getElementById('crtBar');
    const hostelDueText = document.getElementById('hostelDueText');
    const hostelBar = document.getElementById('hostelBar');
    const hostelFeeItem = document.getElementById('hostelFeeItem');
    const totalDuesText = document.getElementById('totalDuesText');
    
    const internshipList = document.getElementById('internshipList');

    // 1. Initial Launch Routine
    if (currentRegNo) {
        // Quietly load the profile by posting the Registration Number as a request
        fetchStudentDashboardQuietly(currentRegNo);
    }

    // 2. Chat Form Submit Action
    chatInputForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const text = chatInput.value.trim();
        if (!text) return;
        
        // Append user chat message
        appendMessage(text, 'user');
        chatInput.value = '';
        
        // Show AI Typing Indicator
        const typingEl = appendTypingIndicator();
        
        // Send request to API
        sendMessageToAPI(text, typingEl);
    });

    // 3. Quick-Prompt Click Events
    document.querySelectorAll('.prompt-tag').forEach(tag => {
        tag.addEventListener('click', () => {
            const promptText = tag.getAttribute('data-prompt');
            appendMessage(promptText, 'user');
            const typingEl = appendTypingIndicator();
            sendMessageToAPI(promptText, typingEl);
        });
    });

    // 4. Sample Registration Tags on Placeholder
    document.querySelectorAll('.reg-tag-sample').forEach(tag => {
        tag.addEventListener('click', () => {
            const sampleReg = tag.textContent.trim();
            appendMessage(sampleReg, 'user');
            const typingEl = appendTypingIndicator();
            sendMessageToAPI(sampleReg, typingEl);
        });
    });

    // 5. Reset Session Action
    clearSessionBtn.addEventListener('click', () => {
        localStorage.removeItem('kl_reg_no');
        currentRegNo = null;
        studentName = null;
        
        // Reset Header
        headerProfile.innerHTML = `<span class="status-dot"></span> Guest Session`;
        
        // Reset Dashboard State
        dashboardContent.classList.add('hidden');
        dashboardPlaceholder.classList.remove('hidden');
        
        appendMessage("Session reset. Dashboard cleared.", 'bot');
    });

    // Send Message API Request
    function sendMessageToAPI(message, typingIndicatorElement) {
        fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                message: message,
                reg_no: currentRegNo
            })
        })
        .then(res => res.json())
        .then(data => {
            // Remove typing indicator
            if (typingIndicatorElement) typingIndicatorElement.remove();
            
            // Render Bot Response Text
            appendMessage(data.reply, 'bot');
            
            // Check if Registration Number is successfully set/updated
            if (data.reg_no) {
                currentRegNo = data.reg_no;
                localStorage.setItem('kl_reg_no', currentRegNo);
                
                // Update header session indicator
                if (data.student_name) {
                    studentName = data.student_name;
                    headerProfile.innerHTML = `<span class="status-dot active"></span> Connected: ${studentName}`;
                }
                
                // Populate Dashboard Cards if structured student data returned
                if (data.data) {
                    updateDashboardUI(data.data);
                }
            } else if (data.need_reg_no) {
                // If backend flags that a valid registration number was reset or is missing,
                // we hide the dashboard and show placeholder.
                localStorage.removeItem('kl_reg_no');
                currentRegNo = null;
                headerProfile.innerHTML = `<span class="status-dot"></span> Guest Session`;
                dashboardContent.classList.add('hidden');
                dashboardPlaceholder.classList.remove('hidden');
            }
        })
        .catch(err => {
            console.error("API error:", err);
            if (typingIndicatorElement) typingIndicatorElement.remove();
            appendMessage("Sorry, I encountered an issue connecting to the portal backend. Please check if the server is running.", 'bot');
        });
    }

    // Silent background load of dashboard on page refresh
    function fetchStudentDashboardQuietly(regNo) {
        fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                message: `Load profile for ${regNo}`,
                reg_no: regNo
            })
        })
        .then(res => res.json())
        .then(data => {
            if (data.reg_no && data.data) {
                currentRegNo = data.reg_no;
                studentName = data.student_name;
                headerProfile.innerHTML = `<span class="status-dot active"></span> Connected: ${studentName}`;
                updateDashboardUI(data.data);
            } else {
                localStorage.removeItem('kl_reg_no');
                currentRegNo = null;
            }
        })
        .catch(err => console.error("Silent sync failed:", err));
    }

    // Render chat bubbles dynamically
    function appendMessage(text, sender) {
        const messageDiv = document.createElement('div');
        messageDiv.classList.add('message', sender === 'user' ? 'user-message' : 'bot-message');
        
        const avatar = document.createElement('div');
        avatar.classList.add('message-avatar');
        avatar.textContent = sender === 'user' ? '👤' : '🤖';
        
        const content = document.createElement('div');
        content.classList.add('message-content');
        
        // Simple Markdown-to-HTML parser for bullet lists, headers, code blocks and lines
        content.innerHTML = formatMarkdown(text);
        
        messageDiv.appendChild(avatar);
        messageDiv.appendChild(content);
        chatMessages.appendChild(messageDiv);
        
        // Auto-scroll chat log to bottom
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    // Typing bubble element builder
    function appendTypingIndicator() {
        const typingDiv = document.createElement('div');
        typingDiv.classList.add('message', 'bot-message');
        
        const avatar = document.createElement('div');
        avatar.classList.add('message-avatar');
        avatar.textContent = '🤖';
        
        const content = document.createElement('div');
        content.classList.add('message-content');
        content.innerHTML = `
            <div class="typing-indicator">
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
            </div>
        `;
        
        typingDiv.appendChild(avatar);
        typingDiv.appendChild(content);
        chatMessages.appendChild(typingDiv);
        chatMessages.scrollTop = chatMessages.scrollHeight;
        return typingDiv;
    }

    // Basic custom Markdown parser to format bot replies
    function formatMarkdown(text) {
        if (!text) return "";
        let html = text;
        
        // Format Headers (e.g. ### Header)
        html = html.replace(/^### (.*$)/gim, '<h3>$1</h3>');
        
        // Format Bold (e.g. **bold**)
        html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
        
        // Format Inline Code (e.g. `code`)
        html = html.replace(/`(.*?)`/g, '<code>$1</code>');
        
        // Format Bullet Lists (handles multiple lines starting with - or *)
        const lines = html.split('\n');
        let inList = false;
        for (let i = 0; i < lines.length; i++) {
            let line = lines[i].trim();
            if (line.startsWith('- ') || line.startsWith('* ')) {
                let content = line.substring(2);
                if (!inList) {
                    lines[i] = '<ul><li>' + content + '</li>';
                    inList = true;
                } else {
                    lines[i] = '<li>' + content + '</li>';
                }
            } else {
                if (inList) {
                    lines[i-1] = lines[i-1] + '</ul>';
                    inList = false;
                }
            }
        }
        if (inList) {
            lines[lines.length - 1] = lines[lines.length - 1] + '</ul>';
        }
        html = lines.join('\n');
        
        // Format links (e.g. [text](url))
        html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" class="chat-link">$1</a>');
        
        // Convert double linebreaks to paragraphs
        html = html.split('\n\n').map(p => {
            if (p.trim().startsWith('<h') || p.trim().startsWith('<ul') || p.trim().startsWith('<li') || p.trim().startsWith('</ul')) {
                return p;
            }
            return `<p>${p.replace(/\n/g, '<br>')}</p>`;
        }).join('');
        
        return html;
    }

    // Update Dashboard Elements using active JSON payload
    function updateDashboardUI(studentData) {
        // Switch view states
        dashboardPlaceholder.classList.add('hidden');
        dashboardContent.classList.remove('hidden');
        
        // 1. Profile Widget
        dbStudentName.textContent = studentData.name || "Student Name";
        dbRegNo.textContent = studentData.reg_no || "2300000000";
        dbBranch.textContent = studentData.branch || "CSE";
        dbDept.textContent = studentData.dept || "CSE";
        dbCluster.textContent = `Cluster ${studentData.cluster || "C1"}`;
        
        // Set Avatar Letter
        if (studentData.name) {
            profileAvatar.textContent = studentData.name.charAt(0);
        }
        
        // 2. Attendance Widget
        const att = studentData.attendance || {};
        const pct = att.attendance_pct !== undefined ? att.attendance_pct : 0;
        
        // Animate circular progress ring
        const radius = 50;
        const circumference = 2 * Math.PI * radius; // ~314.16
        attendanceCircle.style.strokeDasharray = `${circumference} ${circumference}`;
        const offset = circumference - (pct / 100) * circumference;
        attendanceCircle.style.strokeDashoffset = offset;
        
        // Adjust circle colors according to percentage limits
        if (pct >= 75) {
            attendanceCircle.setAttribute('stroke', '#10b981'); // Emerald Green
        } else if (pct >= 65) {
            attendanceCircle.setAttribute('stroke', '#f59e0b'); // Warning Yellow
        } else {
            attendanceCircle.setAttribute('stroke', '#ef4444'); // Danger Red
        }
        
        attendanceText.textContent = `${pct}%`;
        attConducted.textContent = att.total_conducted || 0;
        attAttended.textContent = att.total_attended || 0;
        
        // 3. Timetable Schedule Widget
        timetableList.innerHTML = '';
        const tt = studentData.timetable || {};
        const fac = studentData.faculty || {};
        
        // Fullstack Training timeline entry
        if (tt.fullstack_sec && tt.fullstack_sec !== 'N/A') {
            const fsCard = document.createElement('div');
            fsCard.className = 'timetable-card fullstack';
            fsCard.innerHTML = `
                <div class="tt-header">Fullstack Training</div>
                <div class="tt-title">Web App & Fullstack Fundamentals</div>
                <div class="tt-details">
                    <span>🕒 9:20 AM - 11:00 AM & 1:50 PM - 3:35 PM</span>
                    <span>📍 Room: ${tt.fullstack_room || 'N/A'} (Sec: ${tt.fullstack_sec})</span>
                </div>
            `;
            timetableList.appendChild(fsCard);
        }
        
        // Certification & CC Training entry
        const hasCC = tt.cc_sec && tt.cc_sec !== 'N/A';
        const hasFac = fac.cc_fac_name && fac.cc_fac_name !== 'N/A';
        
        if (hasCC || hasFac) {
            const ccCard = document.createElement('div');
            ccCard.className = 'timetable-card cc';
            ccCard.innerHTML = `
                <div class="tt-header">Coding & Certification (CC)</div>
                <div class="tt-title">${fac.cc_fac_certname || 'Specialization Certification'}</div>
                <div class="tt-details">
                    <span>🕒 Time Slot: ${fac.cc_fac_timeslot || '11:10 AM - 12:50 PM & 3:50 PM - 5:30 PM'}</span>
                    <span>📍 Room: ${tt.cc_room || fac.cc_fac_room || 'N/A'} (Sec: ${tt.cc_sec || fac.cc_fac_sec || 'N/A'})</span>
                </div>
                <div class="tt-faculty">👨‍🏫 Instructor: <strong>${fac.cc_fac_name || 'N/A'}</strong> (Domain: ${fac.cc_fac_domain || 'N/A'})</div>
            `;
            timetableList.appendChild(ccCard);
        }
        
        if (timetableList.innerHTML === '') {
            timetableList.innerHTML = `<div class="timetable-card"><p>No training schedule records for today.</p></div>`;
        }
        
        // 4. Fees Status Widget
        const fees = studentData.fees || {};
        
        // Helper to update progress bar width & dues label
        function setFeeBar(barEl, dueTextEl, valObj) {
            if (!valObj) return;
            const paid = valObj.paid || 0;
            const total = valObj.total || 0;
            const due = valObj.due || 0;
            
            const pct = total > 0 ? (paid / total) * 100 : 100;
            barEl.style.width = `${pct}%`;
            dueTextEl.textContent = due === 0 ? "Paid ✅" : `Rs. ${due.toLocaleString()} Due`;
            
            // Adjust bar gradient color according to due state
            if (due > 0) {
                barEl.style.background = 'linear-gradient(90deg, #f59e0b, #ef4444)';
            } else {
                barEl.style.background = 'linear-gradient(90deg, #10b981, #059669)';
            }
        }
        
        setFeeBar(tuitionBar, tuitionDueText, fees.tuition);
        setFeeBar(crtBar, crtDueText, fees.crt);
        
        if (fees.hostel && fees.hostel.total > 0) {
            hostelFeeItem.classList.remove('hidden');
            setFeeBar(hostelBar, hostelDueText, fees.hostel);
        } else {
            hostelFeeItem.classList.add('hidden');
        }
        
        const dues = fees.total_due !== undefined ? fees.total_due : 0;
        totalDuesText.textContent = dues === 0 ? "Rs. 0 (No Dues)" : `Rs. ${dues.toLocaleString()}`;
        if (dues === 0) {
            totalDuesText.className = "dues-value text-green";
        } else {
            totalDuesText.className = "dues-value";
        }
        
        // 5. Matched Internships Widget
        internshipList.innerHTML = '';
        
        // We retrieve the internship listings from the database if present in the data response.
        // If not, we have a fallback list.
        const jobs = studentData.internships || [
            {
                "title": "NVIDIA Summer CRT Internship",
                "company": "NVIDIA",
                "domain": "Artificial Intelligence / Deep Learning",
                "stipend": "Rs. 45,000 / Mo",
                "apply_link": "https://cdc.klef.edu.in/portal/nvidia"
            },
            {
                "title": "Microsoft App Development Intern",
                "company": "Microsoft",
                "domain": "Software Development / Cloud Integration",
                "stipend": "Rs. 60,000 / Mo",
                "apply_link": "https://cdc.klef.edu.in/portal/microsoft"
            }
        ];
        
        jobs.forEach(job => {
            const card = document.createElement('div');
            card.className = 'intern-card';
            card.innerHTML = `
                <div class="intern-header">
                    <span class="intern-comp">${job.company}</span>
                    <span class="stipend-tag">${job.stipend || 'Stipend Unspecified'}</span>
                </div>
                <div class="intern-title">${job.title}</div>
                <div class="intern-details">
                    <span>💻 Domain: ${job.domain || 'Tech'}</span>
                </div>
                <a href="${job.apply_link || '#'}" target="_blank" class="intern-link">Apply on CDC Portal ↗</a>
            `;
            internshipList.appendChild(card);
        });
    }
});
