document.addEventListener('DOMContentLoaded', function() {
    const videoForm = document.getElementById('video-form');
    const videoUrlInput = document.getElementById('video-url');
    const submitBtn = document.getElementById('submit-btn');
    const loadingDiv = document.getElementById('loading');
    const resultDiv = document.getElementById('result');
    const shareLinkInput = document.getElementById('share-link');
    const copyBtn = document.getElementById('copy-btn');
    const viewLink = document.getElementById('view-link');
    const watchButton = document.getElementById('watch-button');
    const expirationTime = document.getElementById('expiration-time');

    videoForm.addEventListener('submit', function(e) {
        e.preventDefault();
        
        const videoUrl = videoUrlInput.value.trim();
        if (!videoUrl) {
            alert('Please enter a video link');
            return;
        }
        
        // Show loading
        videoForm.classList.add('hidden');
        loadingDiv.classList.remove('hidden');
        resultDiv.classList.add('hidden');
        
        // Create form data
        const formData = new FormData();
        formData.append('url', videoUrl);
        
        // Send request
        fetch('/download', {
            method: 'POST',
            body: formData
        })
        .then(response => response.json())
        .then(data => {
            loadingDiv.classList.add('hidden');
            
            if (data.error) {
                alert('Error: ' + data.error);
                videoForm.classList.remove('hidden');
                return;
            }
            
            // Show result
            resultDiv.classList.remove('hidden');
            shareLinkInput.value = data.link;
            viewLink.href = data.link;
            
            // Check if file is a video to show watch button
            const filename = data.filename.toLowerCase();
            const videoExtensions = ['mp4', 'avi', 'mov', 'mkv', 'webm', 'flv', 'f4v', 'ts', 'm3u8'];
            const isVideo = videoExtensions.some(ext => filename.endsWith('.' + ext));
            
            // Update watch button visibility and link
            if (watchButton) {
                if (isVideo) {
                    watchButton.href = '/file/' + data.filename;
                    watchButton.style.display = 'inline-flex';
                } else {
                    watchButton.style.display = 'none';
                }
            }
            
            // Display slug information if available
            if (data.slug) {
                console.log('Video slug:', data.slug);
                // You can add UI elements to display the slug if needed
            }
            
            // Format expiration time
            const expirationDate = new Date(data.expiration);
            const options = { 
                year: 'numeric', 
                month: 'long', 
                day: 'numeric',
                hour: '2-digit',
                minute: '2-digit'
            };
            expirationTime.textContent = expirationDate.toLocaleDateString('en-US', options);
        })
        .catch(error => {
            loadingDiv.classList.add('hidden');
            videoForm.classList.remove('hidden');
            alert('An error occurred: ' + error.message);
        });
    });
    
    // Copy link functionality
    copyBtn.addEventListener('click', function() {
        shareLinkInput.select();
        document.execCommand('copy');
        
        // Show copied message
        const originalText = copyBtn.innerHTML;
        copyBtn.innerHTML = '<i class="fas fa-check"></i> Copied';
        
        setTimeout(function() {
            copyBtn.innerHTML = originalText;
        }, 2000);
    });
    
    // Reset form when clicking on submit again
    document.querySelector('header').addEventListener('click', function() {
        videoForm.classList.remove('hidden');
        resultDiv.classList.add('hidden');
        videoUrlInput.value = '';
    });
});
