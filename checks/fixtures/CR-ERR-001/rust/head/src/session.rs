impl SessionStore {
    pub fn save_and_reset(&mut self) -> Result<(), BrowserError> {
        let _ = self.write(self.path());
        self.reset();
        Ok(())
    }
}
