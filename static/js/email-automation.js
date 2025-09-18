
class EmailAutomation {
    constructor() {
        this.token = localStorage.getItem('token');
        this.apiBase = '/emails';
    }

    async sendInterviewReminders(applicationIds, interviewDateTime, interviewType = 'interview', additionalDetails = '') {
        try {
            const response = await fetch(`${this.apiBase}/send-interview-reminders`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${this.token}`
                },
                body: JSON.stringify({
                    application_ids: applicationIds,
                    interview_datetime: interviewDateTime,
                    interview_type: interviewType,
                    additional_details: additionalDetails
                })
            });

            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.detail || 'Failed to send interview reminders');
            }
            
            return data;
        } catch (error) {
            console.error('Error sending interview reminders:', error);
            throw error;
        }
    }

    async sendBulkRejections(applicationIds, personalizedMessage = null) {
        try {
            const response = await fetch(`${this.apiBase}/send-bulk-rejections`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${this.token}`
                },
                body: JSON.stringify({
                    application_ids: applicationIds,
                    personalized_message: personalizedMessage
                })
            });

            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.detail || 'Failed to send rejection emails');
            }
            
            return data;
        } catch (error) {
            console.error('Error sending bulk rejections:', error);
            throw error;
        }
    }

    async sendIndividualReminder(applicationId, interviewDateTime, interviewType = 'interview', additionalDetails = '') {
        try {
            const response = await fetch(`${this.apiBase}/send-individual-reminder/${applicationId}`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${this.token}`
                },
                body: JSON.stringify({
                    interview_datetime: interviewDateTime,
                    interview_type: interviewType,
                    additional_details: additionalDetails
                })
            });

            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.detail || 'Failed to send interview reminder');
            }
            
            return data;
        } catch (error) {
            console.error('Error sending individual reminder:', error);
            throw error;
        }
    }

    async sendTestEmail(emailType, recipientEmail, testData = {}) {
        try {
            const response = await fetch(`${this.apiBase}/test-email`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${this.token}`
                },
                body: JSON.stringify({
                    email_type: emailType,
                    recipient_email: recipientEmail,
                    test_data: testData
                })
            });

            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.detail || 'Failed to send test email');
            }
            
            return data;
        } catch (error) {
            console.error('Error sending test email:', error);
            throw error;
        }
    }

    async getEmailStats() {
        try {
            const response = await fetch(`${this.apiBase}/email-stats`, {
                headers: {
                    'Authorization': `Bearer ${this.token}`
                }
            });

            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.detail || 'Failed to get email statistics');
            }
            
            return data;
        } catch (error) {
            console.error('Error getting email stats:', error);
            throw error;
        }
    }

    // Utility methods for UI interaction
    showInterviewReminderModal(selectedApplications) {
        const modal = document.createElement('div');
        modal.className = 'email-modal';
        modal.innerHTML = `
            <div class="modal-content">
                <h3>Send Interview Reminders</h3>
                <p>Send reminders to ${selectedApplications.length} selected candidate(s)</p>
                <form id="interviewReminderForm">
                    <div class="form-group">
                        <label>Interview Date & Time:</label>
                        <input type="datetime-local" id="interviewDateTime" required>
                    </div>
                    <div class="form-group">
                        <label>Interview Type:</label>
                        <select id="interviewType">
                            <option value="interview">General Interview</option>
                            <option value="phone call">Phone Call</option>
                            <option value="video call">Video Call</option>
                            <option value="in-person">In-Person</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label>Additional Details:</label>
                        <textarea id="additionalDetails" placeholder="Meeting link, address, special instructions..."></textarea>
                    </div>
                    <div class="form-actions">
                        <button type="button" onclick="this.closest('.email-modal').remove()">Cancel</button>
                        <button type="submit">Send Reminders</button>
                    </div>
                </form>
            </div>
        `;

        document.body.appendChild(modal);

        const form = document.getElementById('interviewReminderForm');
        form.onsubmit = async (e) => {
            e.preventDefault();
            
            const datetime = document.getElementById('interviewDateTime').value;
            const type = document.getElementById('interviewType').value;
            const details = document.getElementById('additionalDetails').value;
            
            try {
                await this.sendInterviewReminders(selectedApplications, datetime, type, details);
                alert('Interview reminders sent successfully!');
                modal.remove();
            } catch (error) {
                alert('Failed to send reminders: ' + error.message);
            }
        };
    }

    showBulkRejectionModal(selectedApplications) {
        const modal = document.createElement('div');
        modal.className = 'email-modal';
        modal.innerHTML = `
            <div class="modal-content">
                <h3>Send Rejection Emails</h3>
                <p>Send rejection notifications to ${selectedApplications.length} selected candidate(s)</p>
                <form id="bulkRejectionForm">
                    <div class="form-group">
                        <label>Personalized Message (optional):</label>
                        <textarea id="personalizedMessage" placeholder="Add a personal touch to the rejection email..."></textarea>
                    </div>
                    <div class="form-actions">
                        <button type="button" onclick="this.closest('.email-modal').remove()">Cancel</button>
                        <button type="submit">Send Rejections</button>
                    </div>
                </form>
            </div>
        `;

        document.body.appendChild(modal);

        const form = document.getElementById('bulkRejectionForm');
        form.onsubmit = async (e) => {
            e.preventDefault();
            
            const message = document.getElementById('personalizedMessage').value || null;
            
            try {
                await this.sendBulkRejections(selectedApplications, message);
                alert('Rejection emails sent successfully!');
                modal.remove();
            } catch (error) {
                alert('Failed to send rejections: ' + error.message);
            }
        };
    }
}

// Global instance
window.emailAutomation = new EmailAutomation();

// CSS for modals
const style = document.createElement('style');
style.textContent = `
    .email-modal {
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        background: rgba(0, 0, 0, 0.5);
        display: flex;
        align-items: center;
        justify-content: center;
        z-index: 1000;
    }
    
    .email-modal .modal-content {
        background: white;
        padding: 20px;
        border-radius: 8px;
        max-width: 500px;
        width: 90%;
        max-height: 80vh;
        overflow-y: auto;
    }
    
    .email-modal .form-group {
        margin-bottom: 15px;
    }
    
    .email-modal label {
        display: block;
        margin-bottom: 5px;
        font-weight: bold;
    }
    
    .email-modal input, .email-modal select, .email-modal textarea {
        width: 100%;
        padding: 8px;
        border: 1px solid #ddd;
        border-radius: 4px;
        font-size: 14px;
    }
    
    .email-modal textarea {
        height: 80px;
        resize: vertical;
    }
    
    .email-modal .form-actions {
        display: flex;
        gap: 10px;
        justify-content: flex-end;
        margin-top: 20px;
    }
    
    .email-modal button {
        padding: 8px 16px;
        border: none;
        border-radius: 4px;
        cursor: pointer;
        font-size: 14px;
    }
    
    .email-modal button[type="submit"] {
        background: #007bff;
        color: white;
    }
    
    .email-modal button[type="button"] {
        background: #6c757d;
        color: white;
    }
`;
document.head.appendChild(style);
