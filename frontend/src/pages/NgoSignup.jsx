import { Link } from 'react-router-dom';
import AuthLayout from '../components/AuthLayout.jsx';
import FormField from '../components/FormField.jsx';
import FormMessage from '../components/FormMessage.jsx';
import PasswordField from '../components/PasswordField.jsx';
import useValidatedForm from '../components/useValidatedForm.js';
import { registerNgo } from '../api/auth.js';
import {
  required,
  validateEmail,
  validateOptionalPhone,
  validateOptionalPin,
  validatePassword,
  validatePasswordConfirmation,
  validateWebsite,
} from '../validation.js';

const initialValues = {
  ngoName: '', contactPersonName: '', registrationNumber: '', email: '', phone: '', website: '', language: 'en',
  description: '', address: '', city: '', state: '', pinCode: '', password: '', confirmPassword: '',
};

function validate(values) {
  return {
    ngoName: required(values.ngoName, 'NGO name'),
    contactPersonName: required(values.contactPersonName, 'Contact person name'),
    email: validateEmail(values.email),
    phone: validateOptionalPhone(values.phone),
    website: validateWebsite(values.website),
    pinCode: validateOptionalPin(values.pinCode),
    password: validatePassword(values.password),
    confirmPassword: validatePasswordConfirmation(values.password, values.confirmPassword),
  };
}

export default function NgoSignup() {
  const {
    values, errors, success, submitError, isSubmitting, handleChange, handleSubmit,
  } = useValidatedForm(initialValues, validate, async (formValues) => {
    const response = await registerNgo(formValues);
    return response.message;
  });
  const field = (name, label, options = {}) => (
    <FormField id={`ngo-${name}`} name={name} label={label} value={values[name]} onChange={handleChange} error={errors[name]} {...options} />
  );

  return (
    <AuthLayout
      eyebrow="For community organizations"
      title="Create NGO Account"
      description="Share your organization’s details. New accounts remain unverified until reviewed separately."
      wide
    >
      <form className="form-grid" onSubmit={handleSubmit} noValidate>
        <div className="field-full">{field('ngoName', 'NGO name', { autoComplete: 'organization', maxLength: 160 })}</div>
        <div className="field-full">{field('contactPersonName', 'Official contact person', { autoComplete: 'name', maxLength: 160 })}</div>
        {field('registrationNumber', 'NGO registration number', { maxLength: 60, required: false })}
        {field('email', 'Email address', { type: 'email', autoComplete: 'email', maxLength: 254 })}
        {field('phone', 'Phone number', { type: 'tel', autoComplete: 'tel', inputMode: 'tel', maxLength: 14, placeholder: '+91 9876543210', required: false })}
        {field('website', 'Website URL', { type: 'url', autoComplete: 'url', maxLength: 2048, required: false, placeholder: 'https://example.org' })}
        {field('language', 'Language preference', { as: 'select', required: false, children: <><option value="en">English</option><option value="hi">Hindi</option><option value="bn">Bengali</option><option value="ta">Tamil</option><option value="te">Telugu</option></> })}
        <div className="field-full">{field('description', 'Organization description', { as: 'textarea', rows: 4, maxLength: 600, placeholder: 'What does your organization focus on?', required: false })}</div>
        <div className="field-full">{field('address', 'Address', { autoComplete: 'street-address', maxLength: 180, required: false })}</div>
        {field('city', 'City', { autoComplete: 'address-level2', maxLength: 80, required: false })}
        {field('state', 'State', { autoComplete: 'address-level1', maxLength: 80, required: false })}
        {field('pinCode', 'PIN code', { autoComplete: 'postal-code', inputMode: 'numeric', maxLength: 6, required: false })}
        <div className="field-full">
          <PasswordField id="ngo-password" name="password" label="Password" value={values.password} onChange={handleChange} error={errors.password} autoComplete="new-password" maxLength={128} />
        </div>
        <div className="field-full">
          <PasswordField id="ngo-confirm-password" name="confirmPassword" label="Confirm password" value={values.confirmPassword} onChange={handleChange} error={errors.confirmPassword} autoComplete="new-password" maxLength={128} />
        </div>
        <div className="field-full form-actions">
          <button className="button button-primary button-full" type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Creating account…' : 'Register organization'}
          </button>
          <FormMessage>{success}</FormMessage>
          <FormMessage variant="error">{submitError}</FormMessage>
          <p className="form-switch">Already registered? <Link to="/ngo/login">Sign in</Link></p>
          <Link className="back-link" to="/">← Back to Home</Link>
        </div>
      </form>
    </AuthLayout>
  );
}
