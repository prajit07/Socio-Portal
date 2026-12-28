import { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { officerApi } from '../api/client';

// One lookup per signed-in user: officers have an Officer record, other government logins do not.
let cache = { userId: null, promise: null };

export function useOfficer() {
  const { user } = useAuth();
  const isGov = user?.role === 'government';
  const [state, setState] = useState({ officer: null, loading: isGov });

  useEffect(() => {
    if (!isGov) return undefined;
    if (cache.userId !== user.id) {
      cache = {
        userId: user.id,
        promise: officerApi.me().then((r) => r.data).catch(() => null),
      };
    }
    let live = true;
    cache.promise.then((officer) => live && setState({ officer, loading: false }));
    return () => { live = false; };
  }, [isGov, user?.id]);

  return isGov ? state : { officer: null, loading: false };
}
