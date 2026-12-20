import { Link, useNavigate } from 'react-router-dom';
import AuthLayout from '../components/AuthLayout.jsx';
import FormField from '../components/FormField.jsx';
import FormMessage from '../components/FormMessage.jsx';
import PasswordField from '../components/PasswordField.jsx';
import useValidatedForm from '../components/useValidatedForm.js';
import { useAuth } from '../components/AuthProvider.jsx';
import { loginNgo } from '../api/auth.js';
import { validateEmail, validatePassword } from '../validation.js';

const initialValues = { email: '', password: '' };

function validate(values) {
  return {
    email: validateEmail(values.email),
    password: validatePassword(values.password),
  };
}

export default function NgoLogin() {
  const { user, acceptLogin } = useAuth();
  const navigate = useNavigate();
  const {
    values, errors, success, submitError, isSubmitting, handleChange, handleSubmit,
  } = useValidatedForm(initialValues, validate, async (formValues) => {
    const response = await loginNgo(formValues);
    acceptLogin(response.user);
    navigate('/ngo/dashboard', { replace: true });
    return 'You are signed in as an NGO.';
  });

  return (
    <AuthLayout
      eyebrow="Organization portal"
      title="NGO Login"
      description="Access your organization workspace to manage your profile and coordinate donation requests."
      compact
    >
      <form className="stacked-form" onSubmit={handleSubmit} noValidate>
        <FormField id="ngo-login-email" name="email" label="Email address" type="email" value={values.email} onChange={handleChange} error={errors.email} autoComplete="email" maxLength={254} />
        <PasswordField id="ngo-login-password" name="password" label="Password" value={values.password} onChange={handleChange} error={errors.password} autoComplete="current-password" maxLength={128} />
        <div className="form-actions">
          <button className="button button-primary button-full" type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Signing in…' : 'Sign in as NGO'}
          </button>
          <FormMessage>{user?.role === 'NGO' ? success : ''}</FormMessage>
          <FormMessage variant="error">{submitError}</FormMessage>
          <p className="form-switch">New to AI-Powered Smart Donation Application? <Link to="/ngo/signup">Register your organization</Link></p>
          <Link className="back-link" to="/">← Back to home</Link>
        </div>
      </form>
    </AuthLayout>
  );
}
