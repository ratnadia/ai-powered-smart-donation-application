import { Link } from 'react-router-dom';
import AuthLayout from '../components/AuthLayout.jsx';
import FormField from '../components/FormField.jsx';
import FormMessage from '../components/FormMessage.jsx';
import PasswordField from '../components/PasswordField.jsx';
import useValidatedForm from '../components/useValidatedForm.js';
import { useAuth } from '../components/AuthProvider.jsx';
import { loginAdmin } from '../api/auth.js';
import { validateEmail, validatePassword } from '../validation.js';
import { useNavigate } from 'react-router-dom';

const initialValues = { email: '', password: '' };

function validate(values) {
  return {
    email: validateEmail(values.email),
    password: validatePassword(values.password),
  };
}

export default function AdminLogin() {
  const { acceptLogin } = useAuth();
  const navigate = useNavigate();
  const {
    values, errors, success, submitError, isSubmitting, handleChange, handleSubmit,
  } = useValidatedForm(initialValues, validate, async (formValues) => {
    const response = await loginAdmin(formValues);
    acceptLogin(response.user);
    navigate('/admin/dashboard', { replace: true });
    return 'You are signed in as an administrator.';
  });

  return (
    <AuthLayout
      eyebrow="Staff & admin portal"
      title="Admin Login"
      description="This portal is reserved for system administrators."
      compact
    >
      <form className="stacked-form" onSubmit={handleSubmit} noValidate>
        <FormField id="admin-email" name="email" label="Email address" type="email" value={values.email} onChange={handleChange} error={errors.email} autoComplete="email" maxLength={254} />
        <PasswordField id="admin-password" name="password" label="Password" value={values.password} onChange={handleChange} error={errors.password} autoComplete="current-password" maxLength={128} />
        <div className="form-actions">
          <button className="button button-primary button-full" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Signing in…' : 'Continue to admin portal'}</button>
          <FormMessage>{success}</FormMessage>
          <FormMessage variant="error">{submitError}</FormMessage>
          <Link className="back-link" to="/">← Back to home</Link>
        </div>
      </form>
    </AuthLayout>
  );
}
