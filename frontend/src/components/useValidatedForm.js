import { useRef, useState } from 'react';

export default function useValidatedForm(initialValues, validate, onSubmit) {
  const [values, setValues] = useState(initialValues);
  const [errors, setErrors] = useState({});
  const [success, setSuccess] = useState('');
  const [submitError, setSubmitError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const submissionInProgress = useRef(false);

  function handleChange(event) {
    const { name, value } = event.target;
    setValues((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: '' }));
    setSuccess('');
    setSubmitError('');
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (submissionInProgress.current) return;

    const nextErrors = validate(values);
    setErrors(nextErrors);
    setSuccess('');
    setSubmitError('');
    if (Object.values(nextErrors).some(Boolean)) return;

    if (typeof onSubmit !== 'function') {
      setSuccess(onSubmit);
      return;
    }

    submissionInProgress.current = true;
    setIsSubmitting(true);
    try {
      const message = await onSubmit(values);
      setSuccess(message);
    } catch (error) {
      setErrors((current) => ({ ...current, ...error.fieldErrors }));
      setSubmitError(error.message || 'The request could not be completed. Please try again.');
    } finally {
      submissionInProgress.current = false;
      setIsSubmitting(false);
    }
  }

  return {
    values,
    errors,
    success,
    submitError,
    isSubmitting,
    handleChange,
    handleSubmit,
  };
}
