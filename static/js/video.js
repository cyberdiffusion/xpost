document.addEventListener('DOMContentLoaded', function() {
    // Format upload time
    const uploadTimeEl = document.getElementById('upload-time');
    if (uploadTimeEl) {
        const timestamp = uploadTimeEl.getAttribute('data-timestamp');
        const uploadDate = new Date(timestamp);
        const options = { 
            year: 'numeric', 
            month: 'long', 
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        };
        uploadTimeEl.textContent = uploadDate.toLocaleDateString('en-US', options);
    }
    
    // Calculate and show expiration time
    const expirationEl = document.getElementById('expiration');
    if (expirationEl) {
        const timestamp = expirationEl.getAttribute('data-timestamp');
        const uploadDate = new Date(timestamp);
        const expirationDate = new Date(uploadDate.getTime() + (24 * 60 * 60 * 1000)); // 24 hours later
        
        // Calculate remaining time
        const now = new Date();
        const diffMs = expirationDate - now;
        const diffHrs = Math.floor(diffMs / (1000 * 60 * 60));
        const diffMins = Math.floor((diffMs % (1000 * 60 * 60)) / (1000 * 60));
        
        if (diffMs <= 0) {
            expirationEl.textContent = "very soon";
        } else {
            expirationEl.textContent = `${diffHrs} hours ${diffMins} minutes`;
        }
    }
    
    // Copy link functionality
    const copyLinkBtn = document.getElementById('copy-link-btn');
    if (copyLinkBtn) {
        copyLinkBtn.addEventListener('click', function() {
            const link = this.getAttribute('data-link');
            
            // Create temporary input element
            const tempInput = document.createElement('input');
            tempInput.value = link;
            document.body.appendChild(tempInput);
            tempInput.select();
            document.execCommand('copy');
            document.body.removeChild(tempInput);
            
            // Show copied message
            const originalText = this.innerHTML;
            this.innerHTML = '<i class="fas fa-check"></i> Copied';
            
            setTimeout(() => {
                this.innerHTML = originalText;
            }, 2000);
        });
    }
});
