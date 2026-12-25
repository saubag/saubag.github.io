// Shared Firebase setup for the course page, the creator page and the privacy page.
import { initializeApp } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-app.js";
import { getAuth, GoogleAuthProvider, signInWithPopup, signOut, onAuthStateChanged } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-auth.js";
import { getFirestore } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-firestore.js";
import { firebaseConfig } from "./firebase-config.js";

export const ready = !String(firebaseConfig.apiKey).startsWith("PASTE");
export const app = ready ? initializeApp(firebaseConfig) : null;
export const auth = ready ? getAuth(app) : null;
export const db = ready ? getFirestore(app) : null;
export const signIn = () => signInWithPopup(auth, new GoogleAuthProvider());
export const logOut = () => signOut(auth);
export const onUser = cb => ready ? onAuthStateChanged(auth, cb) : cb(null);
