// Saves each learner's progress to their own record once they sign in with Google.
import { ready, db, signIn, logOut, onUser } from "./fb.js";
import { doc, getDoc, setDoc, serverTimestamp } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-firestore.js";

const who = document.getElementById("who"), inBtn = document.getElementById("signin"), outBtn = document.getElementById("signout");

if (!ready) {
  who.textContent = "Progress saves in this browser.";
} else {
  inBtn.hidden = false;
  inBtn.onclick = () => signIn().catch(() => { who.textContent = "Sign-in didn't finish. Try again."; });
  outBtn.onclick = () => logOut();
  onUser(async u => {
    if (!u) {
      window.cloudSave = null;
      who.textContent = "Sign in to keep your progress on every device.";
      inBtn.hidden = false; outBtn.hidden = true;
      return;
    }
    inBtn.hidden = true; outBtn.hidden = false;
    who.textContent = "Signed in as " + (u.displayName || u.email || "you");
    const ref = doc(db, "learners", u.uid);
    const put = st => setDoc(ref, {
      name: u.displayName || "", email: u.email || "",
      lastActive: serverTimestamp(), stats: window.statsOf(), state: st
    }).catch(() => { who.textContent = "Signed in, but your progress didn't save. Check your connection."; });
    try {
      const snap = await getDoc(ref);
      const merged = window.applyCloud(snap.exists() ? snap.data().state : null);
      window.cloudSave = put;
      put(merged); // records the visit and moves any progress made before signing in
    } catch (e) {
      who.textContent = "Signed in, but your saved progress couldn't load.";
    }
  });
}
