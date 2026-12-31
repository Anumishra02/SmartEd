const params = new URLSearchParams(location.search);
const path = location.pathname;
const requestedMode = params.get('mode');
const mode = path.endsWith('/verify') ? 'verify' : path.endsWith('/reset') ? 'reset' :
  (['register', 'forgot'].includes(requestedMode) ? requestedMode : 'login');
const token = params.get('token') || '';

const form = document.querySelector('#auth-form');
const error = document.querySelector('#error');
const title = document.querySelector('#title');
const subtitle = document.querySelector('#subtitle');
const submit = document.querySelector('#submit');
const steps = document.querySelector('#account-steps');
const statusIcon = document.querySelector('#status-icon');
const notice = document.querySelector('#notice');
const resultEmail = document.querySelector('#result-email');
const resultLink = document.querySelector('#result-link');
const resultNote = document.querySelector('#result-note');
const googleArea = document.querySelector('#google-area');
const switchText = document.querySelector('#switch');
const guestLink = document.querySelector('#guest-link');
const signInUrl = '/auth?mode=login';
const linkedAccount = document.querySelector('#linked-account');
const emailInput = form.elements.email;
const emailHandoffKey = 'smarted-auth-email';

const screens = {
  login: ['Sign in to SmartEd', 'Continue where you left off.', 'Sign in'],
  register: ['Create your account', 'Save your study progress.', 'Create account'],
  forgot: ['Reset your password', 'Enter the email address you use for SmartEd.', 'Send reset link'],
  verify: ['Verify your email', 'Confirm your email address to activate your SmartEd account.', 'Verify email'],
  reset: ['Choose a new password', 'Use at least 12 characters for your new password.', 'Update password'],
};

async function api(path, body) {
  const response = await fetch('/api' + path, {
    method: 'POST',
    credentials: 'same-origin',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    const detail = data.detail;
    const message = typeof detail === 'string' ? detail : detail?.message || detail?.[0]?.msg;
    const failure = new Error(message || 'SmartEd could not complete this request.');
    failure.code = detail?.code;
    throw failure;
  }
  return data;
}

function showField(id, visible) {
  const wrapper = document.getElementById(id);
  wrapper.hidden = !visible;
  for (const control of wrapper.querySelectorAll('input, select, button')) control.disabled = !visible;
}

function clearLinkedAccount() {
  linkedAccount.hidden = true;
  emailInput.removeAttribute('aria-invalid');
  emailInput.removeAttribute('aria-describedby');
}

emailInput.addEventListener('input', clearLinkedAccount);
for (const link of linkedAccount.querySelectorAll('a')) {
  link.addEventListener('click', () => {
    try {
      sessionStorage.setItem(emailHandoffKey, emailInput.value.trim());
    } catch {
      // Navigation still works if browser storage is unavailable.
    }
  });
}

for (const toggle of form.querySelectorAll('[data-password-toggle]')) {
  const input = document.getElementById(toggle.getAttribute('aria-controls'));
  const label = input.name === 'confirm' ? 'confirmation password' : 'password';
  toggle.addEventListener('click', () => {
    const reveal = input.type === 'password';
    input.type = reveal ? 'text' : 'password';
    toggle.classList.toggle('password-visible', reveal);
    toggle.setAttribute('aria-label', (reveal ? 'Hide' : 'Show') + ' ' + label);
  });
}

function showStep(current) {
  steps.hidden = false;
  [...steps.children].forEach((step, index) => {
    step.classList.toggle('is-complete', index < current);
    if (index === current) step.setAttribute('aria-current', 'step');
    else step.removeAttribute('aria-current');
  });
}

function showIcon(kind) {
  statusIcon.hidden = false;
  statusIcon.dataset.kind = kind;
}

function setHeading(heading, description) {
  title.textContent = heading;
  subtitle.textContent = description;
  document.title = heading + ' · SmartEd';
}

function footerLink(label, href, prompt = '') {
  const link = document.createElement('a');
  link.href = href;
  link.textContent = label;
  switchText.replaceChildren(prompt, link);
  switchText.hidden = false;
}

function showResult({heading, description, icon, email, note, action = 'Continue to sign in', href = signInUrl}) {
  setHeading(heading, description);
  showIcon(icon);
  form.hidden = true;
  googleArea.hidden = true;
  guestLink.hidden = true;
  switchText.hidden = true;
  notice.hidden = false;
  resultEmail.hidden = !email;
  resultEmail.querySelector('strong').textContent = email || '';
  resultNote.hidden = !note;
  resultNote.textContent = note || '';
  resultLink.textContent = action;
  resultLink.href = href;
  title.focus();
}

function configure() {
  const [heading, description, action] = screens[mode];
  setHeading(heading, description);
  submit.textContent = action;

  const registering = mode === 'register';
  const showPassword = ['login', 'register', 'reset'].includes(mode);
  showField('name-wrap', registering);
  form.elements.name.required = registering;
  showField('email-wrap', !['verify', 'reset'].includes(mode));
  showField('grade-wrap', registering);
  showField('password-wrap', showPassword);
  showField('confirm-wrap', registering);
  form.elements.confirm.required = registering;
  document.querySelector('#forgot-link').hidden = mode !== 'login';
  guestLink.hidden = !['login', 'register'].includes(mode);

  if (registering || mode === 'reset') {
    form.elements.password.autocomplete = 'new-password';
    form.elements.password.minLength = 12;
  }
  if (mode === 'login' || mode === 'forgot') {
    try {
      const savedEmail = sessionStorage.getItem(emailHandoffKey);
      if (savedEmail) emailInput.value = savedEmail;
      sessionStorage.removeItem(emailHandoffKey);
    } catch {
      // The user can enter their email normally.
    }
  }

  if (registering) {
    showStep(0);
    footerLink('Sign in', signInUrl, 'Already have an account? ');
  } else if (mode === 'verify') {
    showStep(1);
    showIcon('mail');
    footerLink('Back to sign in', signInUrl);
  } else if (mode !== 'login') {
    footerLink('Back to sign in', signInUrl);
  }
}
configure();

async function openWorkspace() {
  const response = await fetch('/api/session', {credentials: 'same-origin'});
  if (!response.ok || !(await response.json()).auth?.authenticated) {
    throw new Error('SmartEd could not load your session. Please try signing in again.');
  }
  location.replace('/');
}

async function setupGoogle() {
  if (!['login', 'register'].includes(mode)) return;
  try {
    const config = await fetch('/api/auth/config').then(response => response.json());
    if (!config.google_client_id) return;
    let tries = 0;
    const timer = setInterval(() => {
      if (form.hidden || ++tries > 40) {
        clearInterval(timer);
        return;
      }
      if (!window.google?.accounts?.id) return;
      clearInterval(timer);
      window.google.accounts.id.initialize({
        client_id: config.google_client_id,
        callback: async response => {
          error.textContent = '';
          try {
            await api('/auth/google', {credential: response.credential});
            await openWorkspace();
          } catch (failure) {
            error.textContent = failure.message;
          }
        },
      });
      const button = document.querySelector('#google-button');
      googleArea.hidden = false;
      window.google.accounts.id.renderButton(button, {
        theme: 'outline', size: 'large', shape: 'rectangular',
        text: 'continue_with', width: Math.min(400, Math.floor(button.getBoundingClientRect().width)),
      });
    }, 200);
  } catch {
    googleArea.hidden = true;
  }
}
setupGoogle();

form.addEventListener('submit', async event => {
  event.preventDefault();
  error.textContent = '';
  clearLinkedAccount();
  submit.disabled = true;
  submit.textContent = 'Please wait…';
  const data = new FormData(form);
  const email = data.get('email');
  const password = data.get('password');

  try {
    if (mode === 'register') {
      if (password !== data.get('confirm')) throw new Error('Your passwords do not match.');
      const result = await api('/auth/register', {
        email, name: data.get('name'), grade: Number(data.get('grade')), password,
      });
      showStep(1);
      if (result.verification_url) {
        showResult({
          heading: 'Verify your email',
          description: result.registration_resumed
            ? 'Your account is waiting for verification. Open the new link to continue.'
            : 'One last step before your study space is ready.',
          icon: 'mail', email, action: 'Open verification link', href: result.verification_url,
          note: 'Email delivery is off in this local preview.',
        });
        footerLink('Back to sign in', signInUrl);
      } else {
        showResult({
          heading: 'Check your inbox',
          description: result.registration_resumed
            ? 'We sent a new verification link. Open it to activate your SmartEd account.'
            : 'Open the link we sent you to activate your SmartEd account.',
          icon: 'mail', email,
          note: 'If it hasn’t arrived, check your spam folder.',
        });
      }
    } else if (mode === 'login') {
      await api('/auth/login', {email, password});
      await openWorkspace();
    } else if (mode === 'verify') {
      await api('/auth/verify', {token});
      showStep(2);
      showResult({
        heading: 'Email verified',
        description: 'Your SmartEd account is ready. Sign in to open your study space.',
        icon: 'success',
      });
    } else if (mode === 'forgot') {
      const result = await api('/auth/forgot-password', {email});
      showResult({heading: 'Check your inbox', description: result.message, icon: 'mail'});
    } else if (mode === 'reset') {
      await api('/auth/reset-password', {token, password});
      showResult({
        heading: 'Password updated',
        description: 'You can now sign in with your new password.',
        icon: 'success',
      });
    }
  } catch (failure) {
    if (failure.code === 'email_already_linked') {
      linkedAccount.hidden = false;
      emailInput.setAttribute('aria-invalid', 'true');
      emailInput.setAttribute('aria-describedby', 'linked-account-detail');
      document.querySelector('#linked-account-title').focus();
    } else {
      error.textContent = failure.message;
    }
  } finally {
    submit.disabled = false;
    submit.textContent = screens[mode][2];
  }
});
