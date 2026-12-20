import { Link } from 'react-router-dom';
import AuthLayout from '../components/AuthLayout.jsx';
import FormField from '../components/FormField.jsx';
import FormMessage from '../components/FormMessage.jsx';
import PasswordField from '../components/PasswordField.jsx';
import useValidatedForm from '../components/useValidatedForm.js';
import { registerDonor } from '../api/auth.js';
import {
  required,
  validateEmail,
  validateOptionalPhone,
  validateOptionalPin,
  validatePassword,
  validatePasswordConfirmation,
} from '../validation.js';

const initialValues = {
  firstName: '', lastName: '', email: '', phone: '', language: 'en', address: '', city: '',
  state: '', pinCode: '', password: '', confirmPassword: '',
};

function validate(values) {
  return {
    firstName: required(values.firstName, 'First name'),
    lastName: required(values.lastName, 'Last name'),
    email: validateEmail(values.email),
    phone: validateOptionalPhone(values.phone),
    pinCode: validateOptionalPin(values.pinCode),
    password: validatePassword(values.password),
    confirmPassword: validatePasswordConfirmation(values.password, values.confirmPassword),
  };
}

export default function DonorSignup() {
  const {
    values, errors, success, submitError, isSubmitting, handleChange, handleSubmit,
  } = useValidatedForm(initialValues, validate, async (formValues) => {
    const response = await registerDonor(formValues);
    return response.message;
  });
  const field = (name, label, options = {}) => (
    <FormField id={`donor-${name}`} name={name} label={label} value={values[name]} onChange={handleChange} error={errors[name]} {...options} />
  );

  return (
    <AuthLayout
      eyebrow="For people who want to give"
      title="Create Donor Account"
      description="Join the AI-Powered Smart Donation Application to offer useful items and support organizations serving your community."
      wide
    >
      <form className="form-grid" onSubmit={handleSubmit} noValidate>
        {field('firstName', 'First name', { autoComplete: 'given-name', maxLength: 80 })}
        {field('lastName', 'Last name', { autoComplete: 'family-name', maxLength: 80 })}
        {field('email', 'Email address', { type: 'email', autoComplete: 'email', maxLength: 254 })}
        {field('phone', 'Phone number', { type: 'tel', autoComplete: 'tel', inputMode: 'tel', maxLength: 14, placeholder: '+91 9876543210', required: false })}
        {field('language', 'Language preference', { as: 'select', required: false, children: <><option value="en">English</option><option value="hi">Hindi</option><option value="bn">Bengali</option><option value="ta">Tamil</option><option value="te">Telugu</option></> })}
        <div className="field-full">{field('address', 'Address', { autoComplete: 'street-address', maxLength: 180, required: false })}</div>
        {field('city', 'City', { autoComplete: 'address-level2', maxLength: 80, required: false })}
        {field('state', 'State', { autoComplete: 'address-level1', maxLength: 80, required: false })}
        {field('pinCode', 'PIN code', { autoComplete: 'postal-code', inputMode: 'numeric', maxLength: 6, required: false })}
        <div className="field-full">
          <PasswordField id="donor-password" name="password" label="Password" value={values.password} onChange={handleChange} error={errors.password} autoComplete="new-password" maxLength={128} />
        </div>
        <div className="field-full">
          <PasswordField id="donor-confirm-password" name="confirmPassword" label="Confirm password" value={values.confirmPassword} onChange={handleChange} error={errors.confirmPassword} autoComplete="new-password" maxLength={128} />
        </div>
        <div className="field-full form-actions">
          <button className="button button-primary button-full" type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Creating account…' : 'Create donor profile'}
          </button>
          <FormMessage>{success}</FormMessage>
          <FormMessage variant="error">{submitError}</FormMessage>
          <p className="form-switch">Already have a donor profile? <Link to="/donor/login">Sign in</Link></p>
          <Link className="back-link" to="/">← Back to Home</Link>
        </div>
      </form>
    </AuthLayout>
  );
}
