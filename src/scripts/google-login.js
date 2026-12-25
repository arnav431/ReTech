const button = document.querySelector('#google-login');
const error = document.querySelector('#google-error');
const config = JSON.parse(document.querySelector('#firebase-config').textContent);

try {
  if (!Object.values(config).every(Boolean)) throw new Error('Missing Firebase configuration');
  const [{initializeApp}, {initializeAuth, browserPopupRedirectResolver, inMemoryPersistence,
    GoogleAuthProvider, signInWithPopup, signOut}] = await Promise.all([
    import('https://www.gstatic.com/firebasejs/13.5.1/firebase-app.js'),
    import('https://www.gstatic.com/firebasejs/13.5.1/firebase-auth.js')
  ]);
  const auth = initializeAuth(initializeApp(config), {
    persistence: inMemoryPersistence, popupRedirectResolver: browserPopupRedirectResolver
  });
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({prompt: 'select_account'});
  button.disabled = false;
  button.onclick = async () => {
    button.disabled = true;
    error.textContent = '';
    try {
      const {user} = await signInWithPopup(auth, provider);
      const response = await fetch('/auth/google', {
        method: 'POST',
        headers: {'Content-Type': 'application/json',
          'X-CSRFToken': document.querySelector('[name=csrf_token]').value},
        body: JSON.stringify({idToken: await user.getIdToken()})
      });
      if (response.ok) location.assign((await response.json()).next === '/second-factor' ? '/second-factor' : '/shop');
      else error.textContent = (await response.json()).message;
    } catch (e) {
      if (e.code !== 'auth/popup-closed-by-user') {
        error.textContent = ({
          'auth/unauthorized-domain': 'Add this hostname to Firebase Authentication authorized domains.',
          'auth/operation-not-allowed': 'Enable Google in Firebase Authentication.',
          'auth/popup-blocked': 'Allow pop-ups for this site and try again.'
        })[e.code] || 'Google sign-in failed. Refresh the page and try again.';
      }
    } finally {
      await signOut(auth);
      button.disabled = false;
    }
  };
} catch {
  error.textContent = 'Google sign-in is unavailable. Please use your password.';
}
