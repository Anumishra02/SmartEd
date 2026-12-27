const params = new URLSearchParams(location.search);
const path = location.pathname;
const mode = path.endsWith('/verify') ? 'verify' : path.endsWith('/reset') ? 'reset' : (params.get('mode') || 'login');
const token = params.get('token') || '';
const form = document.querySelector('#auth-form');
const error = document.querySelector('#error');
const notice = document.querySelector('#notice');
const title = document.querySelector('#title');
const subtitle = document.querySelector('#subtitle');
const submit = document.querySelector('#submit');
const nameWrap = document.querySelector('#name-wrap');
const emailWrap = document.querySelector('#email-wrap');
const gradeWrap = document.querySelector('#grade-wrap');
const passwordWrap = document.querySelector('#password-wrap');
const confirmWrap = document.querySelector('#confirm-wrap');
const forgot = document.querySelector('#forgot-link');
const googleArea = document.querySelector('#google-area');
const switchText = document.querySelector('#switch');

async function api(path, body) {
  const response = await fetch('/api' + path, {
    method:'POST', credentials:'same-origin',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'SmartEd could not complete this request.');
  return data;
}
document.addEventListener('click', event => {
  const toggle = event.target.closest('[data-toggle-password]');
  if (!toggle) return;
  const input = form.querySelector('[name="' + toggle.dataset.togglePassword + '"]');
  if (!input) return;
  const reveal = input.type === 'password';
  input.type = reveal ? 'text' : 'password';
  toggle.textContent = reveal ? 'Hide' : 'Show';
  toggle.setAttribute('aria-label', (reveal ? 'Hide ' : 'Show ') + (toggle.dataset.togglePassword === 'confirm' ? 'confirmation password' : 'password'));
  toggle.setAttribute('aria-pressed', String(reveal));
});

function configure() {
  const settings = {
    login:['WELCOME BACK','Sign in to SmartEd','Continue where your learning left off.','Sign in'],
    register:['GET STARTED','Create your account','Your learning progress will follow you across sessions.','Create account'],
    forgot:['ACCOUNT RECOVERY','Forgot your password?','We will send a reset link if an account exists.','Send reset link'],
    verify:['ONE LAST STEP','Verify your email','Confirm your email address to activate your account.','Verify email'],
    reset:['SECURE YOUR ACCOUNT','Choose a new password','Use at least 12 characters.','Update password']
  };
  const current = settings[mode] || settings.login;
  document.querySelector('#eyebrow').textContent=current[0];
  title.textContent=current[1]; subtitle.textContent=current[2]; submit.textContent=current[3];
  nameWrap.hidden=mode!=='register'; nameWrap.querySelector('input').required=mode==='register';
  emailWrap.hidden=['verify','reset'].includes(mode); emailWrap.querySelector('input').required=!emailWrap.hidden;
  gradeWrap.hidden=mode!=='register';
  passwordWrap.hidden=!['login','register','reset'].includes(mode); passwordWrap.querySelector('input').required=['login','register','reset'].includes(mode);
  confirmWrap.hidden=mode!=='register'; confirmWrap.querySelector('input').required=mode==='register';
  forgot.hidden=mode!=='login'; googleArea.hidden=!['login','register'].includes(mode);
  switchText.hidden=!['login','register'].includes(mode);
  if(mode==='register') document.querySelector('[name=password]').autocomplete='new-password';
  if(mode==='reset') document.querySelector('[name=password]').autocomplete='new-password';
  if(mode==='verify'||mode==='reset') {
    const hidden=document.createElement('input'); hidden.type='hidden'; hidden.name='token'; hidden.value=token; form.append(hidden);
  }
  if(mode==='register') switchText.innerHTML='Already have an account? <a href="/auth?mode=login">Sign in</a>';
  else if(mode==='login') switchText.innerHTML='New to SmartEd? <a href="/auth?mode=register">Create an account</a>';
}
configure();

async function setupGoogle() {
  if(!['login','register'].includes(mode)) return;
  try {
    const config=await fetch('/api/auth/config').then(r=>r.json());
    if(!config.google_client_id) { googleArea.hidden=true; return; }
    let tries=0;
    const timer=setInterval(()=>{
      tries++;
      if(window.google?.accounts?.id) {
        clearInterval(timer);
        google.accounts.id.initialize({
          client_id:config.google_client_id,
          callback:async response=>{
            try {
              await api('/auth/google',{credential:response.credential});
              const sessionResponse = await fetch('/api/session', {credentials:'same-origin'});
              const session = await sessionResponse.json();
              if (!sessionResponse.ok || !session.auth?.authenticated) throw new Error('Google sign-in succeeded but the student session could not be loaded.');
              location.replace('/');
            } catch(e) { error.textContent=e.message; }
          }
        });
        google.accounts.id.renderButton(document.querySelector('#google-button'),
          {theme:'outline',size:'large',shape:'pill',text:'continue_with',width:320});
      }
      if(tries>40) clearInterval(timer);
    },200);
  } catch { googleArea.hidden=true; }
}
setupGoogle();

form.addEventListener('submit',async event=>{
  event.preventDefault(); error.textContent=''; notice.textContent='';
  submit.disabled=true; submit.textContent='Please wait…';
  const data=new FormData(form);
  try {
    if(mode==='register') {
      if(data.get('password')!==data.get('confirm')) throw new Error('Your passwords do not match.');
      const result=await api('/auth/register',{
        email:data.get('email'),name:data.get('name'),grade:Number(data.get('grade')),password:data.get('password')
      });
      notice.textContent=result.message;
      if (result.verification_url) {
        const link = document.createElement('a');
        link.href = result.verification_url;
        link.textContent = 'Verify email on this development server';
        link.rel = 'noopener';
        notice.append(document.createElement('br'), link);
      }
      form.hidden=true; googleArea.hidden=true; switchText.hidden=false;
      switchText.innerHTML='<a href="/auth?mode=login">Return to sign in</a>';
    } else if(mode==='login') {
      await api('/auth/login',{email:data.get('email'),password:data.get('password')});
      const sessionResponse = await fetch('/api/session', {credentials:'same-origin'});
      if (!sessionResponse.ok) throw new Error('Sign-in succeeded but the student session could not be loaded. Please refresh and try again.');
      const session = await sessionResponse.json();
      if (!session.auth?.authenticated) throw new Error('Your account session was not established. Please try signing in again.');
      submit.textContent='Opening your learning space…';
      location.replace('/');
    } else if(mode==='verify') {
      await api('/auth/verify',{token:data.get('token')});
      notice.textContent='Email verified. You can now sign in.';
      form.hidden=true; switchText.innerHTML='<a href="/auth?mode=login">Sign in</a>'; switchText.hidden=false;
    } else if(mode==='forgot') {
      const result=await api('/auth/forgot-password',{email:data.get('email')});
      notice.textContent=result.message; form.hidden=true;
      switchText.innerHTML='<a href="/auth?mode=login">Return to sign in</a>'; switchText.hidden=false;
    } else if(mode==='reset') {
      await api('/auth/reset-password',{token:data.get('token'),password:data.get('password')});
      notice.textContent='Password updated. Please sign in.';
      form.hidden=true; switchText.innerHTML='<a href="/auth?mode=login">Sign in</a>'; switchText.hidden=false;
    }
  } catch(e) { error.textContent=e.message; }
  finally { submit.disabled=false; submit.textContent=settingsLabel(); }
});
function settingsLabel() {
  return ({login:'Sign in',register:'Create account',forgot:'Send reset link',verify:'Verify email',reset:'Update password'})[mode] || 'Continue';
}
