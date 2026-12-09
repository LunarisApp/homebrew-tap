cask "lunaris" do
  arch arm: "aarch64-apple-darwin", intel: "x86_64-apple-darwin"

  version "0.0.10"
  sha256 arm: "f02bf7258f753ea42a5e00d6f16b54913e2301c68e8da26a2e66388c25f7bbde",
         intel: "74785c16ab6cb13228d293d8a56b52894b4788e0ef2ea08116fd8f5d802777d1"

  url "https://github.com/LunarisApp/lunaris/releases/download/v#{version}/" \
      "Lunaris-desktop-#{version}-#{arch}.dmg"
  name "Lunaris"
  desc "Offline-first collaborative word processor"
  homepage "https://lunaris.app/"

  depends_on macos: :ventura

  app "Lunaris.app"
end
