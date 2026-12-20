const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const indianPhonePattern = /^(?:\+91[\s-]?)?[6-9]\d{9}$/;
const indianPinPattern = /^[1-9]\d{5}$/;

export function required(value, label) {
  return value.trim() ? '' : `${label} is required.`;
}

export function validateEmail(value) {
  if (!value.trim()) return 'Email address is required.';
  return emailPattern.test(value.trim()) ? '' : 'Enter a valid email address.';
}

export function validatePhone(value) {
  if (!value.trim()) return 'Phone number is required.';
  return indianPhonePattern.test(value.trim())
    ? ''
    : 'Enter a 10-digit Indian mobile number, optionally with +91.';
}

export function validateOptionalPhone(value) {
  return value.trim() ? validatePhone(value) : '';
}

export function validatePin(value) {
  if (!value.trim()) return 'PIN code is required.';
  return indianPinPattern.test(value.trim()) ? '' : 'Enter a valid 6-digit Indian PIN code.';
}

export function validateOptionalPin(value) {
  return value.trim() ? validatePin(value) : '';
}

export function validatePassword(value) {
  if (!value) return 'Password is required.';
  if (value.length < 8) return 'Use at least 8 characters.';
  return value.length <= 128 ? '' : 'Password must be 128 characters or fewer.';
}

export function validatePasswordConfirmation(password, confirmation) {
  if (!confirmation) return 'Please confirm your password.';
  return password === confirmation ? '' : 'Passwords do not match.';
}

export function validateWebsite(value) {
  if (!value.trim()) return '';
  try {
    const url = new URL(value.trim());
    return ['http:', 'https:'].includes(url.protocol) ? '' : 'Enter a valid website URL.';
  } catch {
    return 'Enter a valid website URL, including https://.';
  }
}
