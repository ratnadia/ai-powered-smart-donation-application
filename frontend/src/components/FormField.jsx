export default function FormField({
  id,
  name,
  label,
  value,
  onChange,
  error,
  type = 'text',
  required = true,
  autoComplete,
  inputMode,
  maxLength,
  placeholder,
  as = 'input',
  rows = 4,
  suffix,
  children,
}) {
  const FieldTag = as;
  const errorId = `${id}-error`;
  const describedBy = error ? errorId : undefined;
  const sharedProps = {
    id,
    name,
    value,
    onChange,
    required,
    maxLength,
    placeholder,
    autoComplete,
    inputMode,
    'aria-invalid': Boolean(error),
    'aria-describedby': describedBy,
  };

  return (
    <div className={`form-field${error ? ' has-error' : ''}`}>
      <label htmlFor={id} className="form-label">
        {label}
        {required && <span className="required-mark" aria-hidden="true"> *</span>}
      </label>
      <div className={`field-control-wrap${suffix ? ' has-suffix' : ''}`}>
        <FieldTag
          {...sharedProps}
          className="form-control"
          type={as === 'input' ? type : undefined}
          rows={as === 'textarea' ? rows : undefined}
        >
          {as === 'select' ? children : undefined}
        </FieldTag>
        {suffix}
      </div>
      {error && (
        <span className="field-error" id={errorId} role="alert">
          <svg viewBox="0 0 16 16" fill="currentColor" width="12" height="12" aria-hidden="true">
            <path fillRule="evenodd" d="M8 15A7 7 0 1 0 8 1a7 7 0 0 0 0 14zm-.75-9.75a.75.75 0 0 1 1.5 0v4a.75.75 0 0 1-1.5 0v-4zm.75 6.75a1 1 0 1 0 0-2 1 1 0 0 0 0 2z" clipRule="evenodd"/>
          </svg>
          {error}
        </span>
      )}
    </div>
  );
}
