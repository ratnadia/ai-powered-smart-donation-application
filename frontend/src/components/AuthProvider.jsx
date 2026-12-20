import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { getCurrentSession, logout } from '../api/auth.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    getCurrentSession()
      .then((session) => {
        if (active) setUser(session.authenticated ? session.user : null);
      })
      .catch((sessionError) => {
        if (active) setError(sessionError.message);
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  function acceptLogin(authenticatedUser) {
    setUser(authenticatedUser);
    setError('');
  }

  async function signOut() {
    setIsLoading(true);
    setError('');
    try {
      await logout();
      setUser(null);
    } catch (logoutError) {
      setError(logoutError.message);
    } finally {
      setIsLoading(false);
    }
  }

  const value = useMemo(
    () => ({ user, isLoading, error, acceptLogin, signOut }),
    [user, isLoading, error],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === null) {
    throw new Error('useAuth must be used within an AuthProvider.');
  }
  return context;
}
