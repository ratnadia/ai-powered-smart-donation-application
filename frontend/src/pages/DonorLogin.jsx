import { Link, useNavigate } from 'react-router-dom';
import AuthLayout from '../components/AuthLayout.jsx';
import FormField from '../components/FormField.jsx';
import FormMessage from '../components/FormMessage.jsx';
import PasswordField from '../components/PasswordField.jsx';
import useValidatedForm from '../components/useValidatedForm.js';
import { useAuth } from '../components/AuthProvider.jsx';
import { loginDonor } from '../api/auth.js';
import { validateEmail, validatePassword } from '../validation.js';

const initialValues = { email: '', password: '' };

function validate(values) {
  return {
    email: validateEmail(values.email),
    password: validatePassword(values.password),
  };
}

export default function DonorLogin() {
  const { user, acceptLogin } = useAuth();
  const navigate = useNavigate();
  const {
    values, errors, success, submitError, isSubmitting, handleChange, handleSubmit,
  } = useValidatedForm(initialValues, validate, async (formValues) => {
    const response = await loginDonor(formValues);
    acceptLogin(response.user);
    navigate('/donor/dashboard', { replace: true });
    return 'You are signed in as a donor.';
  });

  return (
    <AuthLayout
      eyebrow="Donor portal"
      title="Donor Login"
      description="Access the donation platform to offer useful items and support organizations serving your community."
      compact
    >
      <form className="stacked-form" onSubmit={handleSubmit} noValidate>
        <FormField id="donor-login-email" name="email" label="Email address" type="email" value={values.email} onChange={handleChange} error={errors.email} autoComplete="email" maxLength={254} />
        <PasswordField id="donor-login-password" name="password" label="Password" value={values.password} onChange={handleChange} error={errors.password} autoComplete="current-password" maxLength={128} />
        <div className="form-actions">
          <button className="button button-primary button-full" type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Signing in…' : 'Sign in as donor'}
          </button>
          <FormMessage>{user?.role === 'DONOR' ? success : ''}</FormMessage>
          <FormMessage variant="error">{submitError}</FormMessage>
          <p className="form-switch">New to AI-Powered Smart Donation Application? <Link to="/donor/signup">Create a donor account</Link></p>
          <Link className="back-link" to="/">← Back to home</Link>
        </div>
      </form>
    </AuthLayout>
  );
}
